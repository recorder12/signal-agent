import json, unittest
from datetime import date, timedelta

from signal_agent import figures as f


def data(patents=True):
    row = lambda n, now, **k: {"name": n, "kind": "method", "now": now, "before": now / 2, "change": 100.0, "one": False, "in_papers": None, "weekly": [1.0] * 52 + [2.0] * 52} | k
    layer = {"papers": {"through": "2026-12-20", "keywords": {"month": {"rising": [row(f"K{i}", 30 + i) for i in range(4)] + [row("GPT-9", 99, kind="product")]}}}}
    pats = {"through": "2026-12-24", "weeks": [(date(2024, 12, 30) + timedelta(weeks=i)).isoformat() for i in range(104)], "keywords": {"year": {"rising": [
        row("Robot", 120, in_papers={"now": 9, "change": 20.0, "weekly": [4.0] * 104}), row("One firm", 500, one=True, in_papers={"weekly": [1.0] * 104}), row("RAG", 300), row("Fiber", 90)]}}}
    month = lambda yoy: {"periods": {"month": {"yoy": yoy}}}
    jobs = {"postings": {"through": "2026-12-04", "rows": [{"name": "All postings"} | month(5.0)] + [{"name": f"Job {i}"} | month(i - 5.0) for i in range(20)]}, "ai": {"AI": {"through": "2026-11-30", "weekly": [4.0] * 100 + [8.0] * 4}}}
    raised = {"highlights": [{"name": f"Co {i}", "date": "2026-12-01", "sold": i * 10_000_000} for i in range(1, 5)] + [{"name": "Old", "date": "2026-10-01", "sold": 9e9}]}
    return layer, raised, jobs, pats


class FigureTests(unittest.TestCase):
    def test_numbers(self):
        out = {x["id"]: x for x in f.build(*data())}
        self.assertEqual(list(out), ["two_sources", "patents", "papers", "jobs", "ai_jobs", "raises"])
        a, b = out["two_sources"]["panels"][0]["series"]
        self.assertEqual((len(out["two_sources"]["panels"]), a["values"][0], a["values"][-1], b["values"][-1], len(a["values"])), (1, 100.0, 200.0, 100.0, len(out["two_sources"]["weeks"])))
        self.assertEqual([r["name"] for r in out["patents"]["rows"]], ["RAG", "Robot", "Fiber"])
        self.assertNotIn("GPT-9", json.dumps(out["papers"]))
        self.assertEqual((len(out["jobs"]["rows"]), out["jobs"]["rows"][-1]["value"], out["raises"]["rows"][0]), (11, -5.0, {"name": "Co 4", "value": 40.0}))
        self.assertEqual((len(out["ai_jobs"]["weeks"]), out["ai_jobs"]["weeks"][-1]), (104, "2026-11-30"))
        json.dumps(out)
        self.assertEqual([x["id"] for x in f.build(data()[0])], ["papers"])

    def test_charts_belong_to_layers(self):
        self.assertEqual({x["layer"] for x in f.build(*data())}, {1})
        spread = {"through": "2026-12-20", "topics": [{"name": f"T{i}", "stage": "early", "score": 40 + i} for i in range(4)] + [{"name": "Q", "stage": "quiet", "score": 5}]}
        census = {"census": {"latest_month": "2026-11", "sectors": [{"code": str(i), "name": f"S{i}", "yoy_3m": i - 5.0} for i in range(12)]}}
        short = {"filings": {"days": 100}, "numbers": {"prices": {"month": "2026-11"}}, "bottlenecks": [{"name": f"B{i}", "said_by": i, "numbers": [{"kind": "price", "series": f"W{i}", "name": f"P{i}", "year": 10.0 + i}]} for i in range(5)]}
        out = {x["id"]: x for x in f.build(*data(), census, spread, short)}
        self.assertEqual({k: out[k]["layer"] for k in ("topics", "applications", "shortages", "prices")}, {"topics": 2, "applications": 3, "shortages": 4, "prices": 4})
        self.assertEqual((out["topics"]["rows"][0]["value"], len(out["applications"]["rows"]), [r["value"] for r in out["shortages"]["rows"]]), (43, 9, [4, 3, 2]))

    def test_axis_and_drawing(self):
        self.assertEqual([f.nice(v) for v in (8.1, 100, 337, 1321)], [[0, 2.5, 5.0, 7.5, 10.0], [0, 25.0, 50.0, 75.0, 100.0], [0, 100, 200, 300, 400], [0, 500.0, 1000.0, 1500.0]])
        for x in f.build(*data()):
            self.assertGreater(f.draw(x, 480, "Helvetica", "Helvetica-Bold").height, 50)


if __name__ == "__main__":
    unittest.main()
