import json, tempfile, unittest
from datetime import date, datetime, timezone
from pathlib import Path

from signal_agent import activity, filings as f, supervisor as s
from signal_agent.models import ModelError, Reply
from signal_agent.web import SourceError

NOW = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
quiet = lambda s: None
MASTER = """Description: Daily Index
CIK|Company Name|Form Type|Date Filed|File Name
--------------------
1|ACME CORP|8-K|20261224|edgar/data/1/0001-26-000001.txt
2|ACME SUB|8-K|20261224|edgar/data/2/0001-26-000001.txt
3|BETA INC|10-Q|20261224|edgar/data/3/0001-26-000002.txt
4|FUND|4|20261224|edgar/data/4/0001-26-000003.txt
"""
FORM = """Form Type   Company Name   CIK   Date Filed  File Name
-----
8-K         ACME CORP      1     20261224    edgar/data/1/0001-26-000001.txt
8-K         ACME SUB       2     20261224    edgar/data/2/0001-26-000001.txt
10-Q        BETA INC       3     20261224    edgar/data/3/0001-26-000002.txt
4           FUND           4     20261224    edgar/data/4/0001-26-000003.txt
"""
ACME = """<SEC-HEADER>
ITEM INFORMATION:		Entry into a Material Definitive Agreement
ITEM INFORMATION:		Financial Statements and Exhibits
</SEC-HEADER>
<DOCUMENT>
<TYPE>8-K
<FILENAME>a.htm
<TEXT><p>See the press release.</p></TEXT>
</DOCUMENT><DOCUMENT>
<TYPE>EX-99.1
<FILENAME>pr.htm
<TEXT><p>ACME today said it will build a <b>new manufacturing&nbsp;facility</b> in Ohio for $900 million, its first in memory chips.</p></TEXT>
</DOCUMENT><DOCUMENT>
<TYPE>EX-10.1
<FILENAME>c.htm
<TEXT>supply agreement boilerplate</TEXT></DOCUMENT>"""
BETA = "<DOCUMENT>\n<TYPE>10-Q\n<FILENAME>q.htm\n<TEXT>We may face a supply shortage in the future.</TEXT></DOCUMENT>"


def get(url):
    if url.endswith("index.json"):
        return json.dumps({"directory": {"item": [{"name": "master.20261224.idx"}, {"name": "form.20261224.idx"}, {"name": "master.20260101.idx"}]}}).encode()
    return (MASTER if "master" in url else FORM).encode()


def read(url, limit):
    return (ACME if "000001" in url else BETA).encode()


class Store:
    def __init__(self):
        self.r, self.d = {}, {}
    def day(self, d): return self.d.get(d)
    def save_day(self, d, data): self.d[d] = data
    def days(self, since): return [{"date": k, "filings": v["filings"], "unread": v["unread"], "matched": 0, "shown": 0} for k, v in self.d.items()]
    def ids(self, d): return {k for k, r in self.r.items() if r["date"] == d}
    def save(self, row, passages, searched):
        r = self.r.setdefault(row["id"], dict(row))
        merged = [p for p in r.get("passages", []) if p["topic"] not in searched] + passages
        if merged and merged != r.get("passages"):
            r.update(passages=merged, state="waiting")
    def waiting(self, since, limit): return [r for r in self.r.values() if r.get("state") == "waiting"][:limit]
    def reopen(self, since, rule):
        for r in self.r.values():
            if r.get("state") == "judged" and r["verdict"].get("rule") != rule:
                r["state"] = "waiting"
    def count_waiting(self, since): return len(self.waiting(since, 999))
    def judged(self, i, v): self.r[i].update(verdict=v, state="judged")
    def shown(self, since): return [r for r in self.r.values() if r.get("verdict", {}).get("shown")]


GOOD = {"event": True, "topic": "capital-investment", "what": "ACME will build a new factory in Ohio for $900 million.", "importance": "high",
        "quote": "build a new manufacturing facility in Ohio for $900 million"}


class Says:
    def __init__(self, answer):
        self.answer, self.seen = answer, []
    def ask(self, instructions, content, limit=0):
        if isinstance(self.answer, Exception):
            raise self.answer
        self.seen.append(content)
        rows = json.loads(content.split("<filings>\n")[1].split("\n</filings>")[0])
        return Reply(json.dumps({"rows": [{"id": r["id"], **self.answer} for r in rows]}), "m")


def go(first=GOOD, second=GOOD, store=None, previous=None):
    store = store or Store()
    a, b = Says(first), Says(second)
    return f.run(previous, store, a, b, NOW, get, read, quiet), store, b


REAL = f.TOPICS


def setUpModule():  # BK edits the real keyword list from GitHub, so tests use their own
    f.TOPICS = Path(tempfile.mkdtemp()) / "topics.json"
    f.TOPICS.write_text(json.dumps([
        {"id": "new-business", "name": "New business", "phrases": ["new business line"]},
        {"id": "capital-investment", "name": "Factory or equipment investment", "phrases": ["new manufacturing facility", "break ground"]},
        {"id": "acquisition", "name": "Merger or acquisition", "phrases": ["agreement and plan of merger", "definitive agreement to acquire"]}]))


def tearDownModule():
    f.TOPICS = REAL


class FilingTests(unittest.TestCase):
    def test_whole_run(self):
        out, store, second = go()
        self.assertEqual(out["collected"], {"new": 2, "unread": 0})
        h = out["highlights"][0]
        self.assertEqual((h["company"], h["topic"], h["importance"], h["url"]),
                         ("ACME CORP", "capital-investment", "high", "https://www.sec.gov/Archives/edgar/data/1/000126000001/pr.htm"))
        self.assertNotIn("new factory", second.seen[0])  # Claude does not see Gemini's answer
        self.assertNotIn("passages", store.r["0001-26-000002"])  # a stock warning without a number
        self.assertEqual([e["kind"] for e in activity.filing_events(None, out)], ["change", "check"])
        again, _, _ = go(store=store)
        self.assertEqual(again["collected"]["new"], 0)
        self.assertEqual([e["kind"] for e in activity.filing_events(out, again)], ["check"])

    def test_both_models_must_agree(self):
        self.assertEqual(go(second={"event": False})[0]["highlights"], [])
        self.assertEqual(go(second=GOOD | {"importance": "medium"})[0]["highlights"][0]["importance"], "medium")
        self.assertEqual(go(first=GOOD | {"importance": "low"})[0]["highlights"], [])

    def test_invented_quote_or_number_is_refused(self):
        self.assertEqual(go(first=GOOD | {"quote": "ACME won a very large order today"})[0]["highlights"], [])
        self.assertEqual(go(first=GOOD | {"what": "ACME will spend $950 million."})[0]["highlights"], [])

    def test_old_news_is_refused(self):
        self.assertEqual(go(first=GOOD | {"when": "2025-10-15"})[0]["highlights"], [])
        self.assertEqual(len(go(first=GOOD | {"when": "2026-12-20"})[0]["highlights"]), 1)

    def test_a_new_prompt_judges_again(self):
        _, store, _ = go()
        store.r["0001-26-000001"]["verdict"]["rule"] = "older"
        self.assertEqual(go(store=store)[0]["judged"]["read"], 1)
        self.assertEqual(go(store=store)[0]["judged"]["read"], 0)

    def test_two_sides_of_a_deal_are_one_event(self):
        row = lambda c, d, w: {"company": c, "date": d, "topic": "acquisition", "what": w, "second": ""}
        rows = [row("CAPITAL ONE FINANCIAL CORP", "2026-12-21", "Capital One Financial Corporation agreed to buy Cars.com Inc."),
                row("Cars.com Inc.", "2026-12-21", "Cars.com Inc. agreed to a merger with Capital One Financial Corporation."),
                row("Cars.com Inc.", "2026-12-22", "Cars.com signed the agreement."), row("ADT Inc.", "2026-12-21", "ADT agreed to a merger with Abode.")]
        out = f.join_deals(rows)
        self.assertEqual([(r["company"], r["also"]) for r in out], [("CAPITAL ONE FINANCIAL CORP", ["Cars.com Inc."]), ("ADT Inc.", [])])

    def test_models_down_keeps_filings_in_line(self):
        out, store, _ = go(first=ModelError("503"))
        self.assertEqual((out["judged"]["failed"], store.count_waiting("")), (1, 1))
        self.assertEqual(len(go(store=store)[0]["highlights"]), 1)

    def test_sec_down_is_an_error_and_keeps_highlights(self):
        first, store, _ = go()
        def down(url):
            raise SourceError("HTTP 503")
        out = f.run(first, store, Says(GOOD), Says(GOOD), NOW, down, read, quiet)
        self.assertEqual((out["sources"]["filings"]["status"], len(out["highlights"])), ("source_error", 1))

    def test_a_new_keyword_is_searched_in_past_days_and_removed_groups_disappear(self):
        original, f.TOPICS = f.TOPICS, Path(tempfile.mkdtemp()) / "t.json"
        try:
            f.TOPICS.write_text(original.read_text())
            _, store, _ = go()
            self.assertEqual(f.change_topic("add", " Memory ", "memory chip, HBM"), "New group Memory: memory chip, HBM")
            out, _, _ = go(GOOD | {"topic": "memory"}, GOOD | {"topic": "memory"}, store)
            self.assertEqual([h["topic"] for h in out["highlights"]], ["memory"])
            self.assertEqual(len({p["topic"] for p in store.r["0001-26-000001"]["passages"]}), 2)
            f.change_topic("add", "memory", "DRAM")
            self.assertEqual(f.topics()[-1]["phrases"], ["memory chip", "HBM", "DRAM"])
            f.change_topic("remove", "Memory", "")
            self.assertEqual(go(store=store)[0]["highlights"], [])
            for bad in (("add", "", "x"), ("add", "A", ""), ("add", "A", "ab"), ("remove", "Nothing", "")):
                with self.assertRaises(ValueError):
                    f.change_topic(*bad)
        finally:
            f.TOPICS = original

    def test_official_items_are_read_once_and_again_after_a_failure(self):
        def down(u, l): raise SourceError("503")
        rows = lambda: [{"id": "1", "form": "8-K", "url": "https://x/000001/a.htm"}, {"id": "2", "form": "10-Q", "url": "https://x/2/b.htm"}]
        first = rows()
        f.add_items(first, None, down, quiet)
        self.assertEqual([r["items"] for r in first], [None, []])
        second = rows()
        f.add_items(second, {"highlights": first}, read, quiet)
        self.assertEqual(second[0]["items"], ["Entry into a Material Definitive Agreement"])
        third = rows()
        f.add_items(third, {"highlights": second}, down, quiet)
        self.assertEqual(third[0]["items"], second[0]["items"])

    def test_supervisor(self):
        data = go()[0]
        def look(d, reader=read):
            n = s.Notes()
            s.check_filings(n, d, get, reader)
            return [r["status"] for r in n.rows]
        self.assertEqual(look(data), [s.PASS, s.PASS])
        self.assertEqual(look(data | {"days": [data["days"][0] | {"filings": 9}]})[0], s.FAIL)
        self.assertEqual(look(data, lambda u, l: BETA.encode())[1], s.FAIL)
        self.assertEqual(look(None), [s.WAITING])

    def test_space(self):
        n = s.Notes()
        s.check_space(n, {"storageSize": 400e6, "indexSize": 2e6, "dataSize": 150e6})
        s.check_space(n, {"storageSize": 1e6, "indexSize": 2e6, "dataSize": 400e6})
        self.assertEqual([r["status"] for r in n.rows], [s.PASS, s.FAIL])


if __name__ == "__main__":
    unittest.main()
