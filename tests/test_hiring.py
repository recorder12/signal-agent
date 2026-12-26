import json, unittest
from datetime import date, datetime, timedelta, timezone

from signal_agent import activity, hiring as h, supervisor as s
from signal_agent.web import SourceError

NOW = datetime(2026, 12, 26, 13, tzinfo=timezone.utc)
END = date(2026, 12, 4)
DAYS = [(END - timedelta(days=i)).isoformat() for i in range(1700)][::-1]
NAMES = ["Software Development", "Production, Operations & Support"] + [f"Job {i}" for i in range(30)]


def value(name, i):  # "Job 0" jumps in the last four weeks
    return 130 if name == "Job 0" and i >= len(DAYS) - 28 else 100 + (i // 7) % 3


TOTAL = ("date,jobcountry,indeed_job_postings_index_SA,indeed_job_postings_index_NSA,variable\n" + "".join(f"{d},US,{value('', i)},1,{v}\n" for i, d in enumerate(DAYS) for v in ("total postings", "new postings"))).encode()
SECTORS = ("date,jobcountry,indeed_job_postings_index,variable,display_name\n" + "".join(
    f'{d},US,{value(n, i)},{v},{chr(34) + n + chr(34) if "," in n else n}\n' for n in NAMES for i, d in enumerate(DAYS) for v in ("total postings", "new postings"))).encode()
AI = ("date,jobcountry,AI_share_postings\n" + "".join(f"{d},US,8\n{d},CA,1\n" for d in DAYS)).encode()


def get(url):
    if "fred" in url:
        day = url.split("cosd=")[1][:10]
        return f"observation_date,X\n{day},{1600 if 'JTSJOL' in url else value('', len(DAYS) - 1)}\n".encode()
    return TOTAL if "aggregate" in url else SECTORS if "sector" in url else AI


def send(url, body):
    months = [(y, m) for y in (2024, 2025, 2026) for m in range(1, 13) if (y, m) <= (2026, 10)]
    return {"status": "REQUEST_SUCCEEDED", "message": [], "Results": {"series": [{"seriesID": i, "data": [
        {"year": str(y), "period": f"M{m:02d}", "value": str((1600 if "000000000000000" in i else 100) * (1 if y < 2026 or "000000000000000" in i else 1))} for y, m in months]} for i in body["seriesid"]]}}


class HiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = {}
        cls.out = h.run(None, cls.box, NOW, get, send)

    def test_numbers(self):
        o = self.out
        rows = {r["name"]: r for r in o["postings"]["rows"]}
        self.assertEqual((len(rows), o["postings"]["rows"][0]["name"], o["postings"]["rows"][1]["name"], o["postings"]["through"]), (33, h.ALL, "Job 0", "2026-12-04"))
        self.assertEqual((rows["Job 0"]["periods"]["month"]["now"], rows["Job 0"]["record"], rows["Job 1"]["record"]), (130, "rise", None))
        self.assertEqual((o["openings"]["month"], o["openings"]["rows"][0]["openings"], o["openings"]["rows"][0]["yoy_3m"]), ("2026-10", 1_600_000, 0.0))
        self.assertEqual((o["ai"]["AI"]["share"], self.box["postings"]["through"]), (8, "2026-12-04"))
        json.dumps(o)

    def test_record_in_both_directions(self):
        flat = [100 + i % 2 for i in range(300)]
        self.assertEqual([h.record(flat), h.record(flat[:-4] + [120] * 4), h.record(flat[:-4] + [80] * 4)], [None, "rise", "fall"])
        self.assertIsNone(h.record(flat[:240] + [60] * 56 + [58] * 4))

    def test_one_source_down_keeps_its_last_data(self):
        def down(url, body): raise SourceError("503")
        out = h.run(self.out, None, NOW, get, down)
        self.assertEqual((out["openings"], out["sources"]["openings"]["status"], out["sources"]["postings"]["status"]), (self.out["openings"], "source_error", "ok"))
        self.assertEqual([e["kind"] for e in activity.hiring_events(self.out, out)], ["error"])
        refused = h.run(None, None, NOW, get, lambda u, b: {"status": "REQUEST_NOT_PROCESSED", "message": ["limit"]})
        self.assertIsNone(refused["openings"])

    def test_a_missing_day_is_an_error(self):
        gone = (END - timedelta(days=70)).isoformat().encode()
        hole = lambda u: b"\n".join(l for l in get(u).split(b"\n") if not l.startswith(gone))
        self.assertEqual(h.run(None, None, NOW, hole, send)["sources"]["postings"]["status"], "source_error")

    def test_events(self):
        self.assertEqual([e["kind"] for e in activity.hiring_events(None, self.out)], ["change", "check", "check"])
        self.assertEqual([e["title"] for e in activity.hiring_events(self.out, self.out)], ["No new hiring data"])

    def test_supervisor(self):
        def look(d, g=get):
            n = s.Notes()
            s.check_hiring(n, d, g)
            return [r["status"] for r in n.rows]
        self.assertEqual(look(self.out), [s.PASS] * 3)
        wrong = json.loads(json.dumps(self.out))
        for r in wrong["postings"]["rows"]:
            r["latest"] += 9
            r["periods"]["month"]["change"] += 1
        wrong["openings"]["rows"][0]["openings"] += 1000
        self.assertEqual(look(wrong), [s.FAIL] * 3)
        def down(u): raise SourceError("503")
        self.assertEqual(look(self.out, down), [s.UNKNOWN] * 3)


if __name__ == "__main__":
    unittest.main()
