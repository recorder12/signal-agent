import json, unittest
from datetime import datetime, timedelta, timezone

from signal_agent import activity, companies as c, supervisor as s
from signal_agent.models import ModelError
from signal_agent.web import SourceError

NOW = datetime(2026, 12, 28, 15, tzinfo=timezone.utc)
SEC = json.dumps({str(i): {"cik_str": k, "ticker": t, "title": n} for i, (k, t, n) in enumerate([(1, "MU", "MICRON TECHNOLOGY INC"), (2, "TSM", "TAIWAN SEMICONDUCTOR MANUFACTURING CO LTD"), (3, "GOOGL", "Alphabet Inc."), (3, "GOOG", "Alphabet Inc."), (4, "DE", "DEERE & CO")])}).encode()
FILED = {"highlights": [{"company": "DEERE & CO", "what": "It buys a firm.", "date": "2026-12-20", "url": "https://www.sec.gov/Archives/edgar/data/4/x.htm"}]}
RAISED = {"highlights": [{"name": "Young AI, Inc.", "sold": 30_000_000, "industry": "Other", "founded": 2026, "date": "2026-12-20", "note": None}, {"name": "Old Labs LLC", "sold": 5e7, "industry": "Other", "founded": 2010, "date": "2026-12-20", "note": None}]}
PATENTS = {"through": "2026-12-24", "companies": {"quarter": [{"name": "Micron Technology, Inc.", "now": 709, "change": 25.5, "yoy": 30.0}, {"name": "Taiwan Semiconductor Manufacturing Company, Ltd.", "now": 9, "change": -5.0, "yoy": 1.0}]},
           "keywords": {"quarter": {"rising": [{"name": "Bonding pad", "who": [{"name": "Google LLC", "count": 5}, {"name": "Tiny", "count": 1}]}]}}}
SHORT = {"run_at": "2026-12-28T00:00:00+00:00", "bottlenecks": [{"name": "Memory chips", "companies": [{"company": "DEERE JOHN CAPITAL CORP", "ticker": "", "cik": "99", "side": "buyer", "quote": "short of memory", "date": "2026-12-01", "url": "https://sec.gov/a"}],
         "note": {"at": "2026-12-27", "suppliers": [{"company": "Micron", "ticker": "NASDAQ: MU", "does": "Memory", "source": {"url": "https://m.com"}}, {"company": "TSMC", "ticker": "TSM", "source": {"url": "https://t.com"}}, {"company": "Wrong Name", "ticker": "MU", "source": {"url": "https://w.com"}}]}, "solvers": []}]}
SPREAD = {"topics": [{"phrase": "gemini", "name": "Gemini Neon", "plain": "A model", "stage": "early", "score": 61}, {"phrase": "q", "name": "Quiet", "plain": "", "stage": "quiet", "score": 1}]}


class Finder:
    calls = 0

    def search(self, *a):
        self.calls += 1
        return type("R", (), {"text": json.dumps({"companies": [{"company": "Google", "ticker": "", "source": "https://g.com"}, {"company": "Invented", "source": "https://no.com"}]})}), {"https://g.com": "G"}


def go(before=None, now=NOW, get=lambda u: SEC, **k):
    return c.run(before, **({"filed": FILED, "raised": RAISED, "patented": PATENTS, "spreading": SPREAD, "short": SHORT} | k), now=now, get=get)


class Companies(unittest.TestCase):
    def setUp(self):
        self.review = c.review
        c.review = lambda: {"approved": [], "hidden": []}
        self.addCleanup(lambda: setattr(c, "review", self.review))

    def by(self, out):
        return {x["name"]: x for x in out["companies"]}

    def test_names_of_one_company_are_joined(self):
        out = go(model=Finder())
        by = self.by(out)
        self.assertEqual((by["Micron"]["layers"], by["Micron"]["ticker"], by["Micron"]["cik"]), ([1, 4], "MU", 1))
        self.assertEqual((by["Google"]["layers"], by["Google"]["ticker"]), ([1, 2], "GOOGL"))
        self.assertEqual(by["TSMC"]["ticker"], "TSM")
        self.assertNotIn("Invented", by)
        self.assertEqual(out["companies"][0]["apart"], 2)

    def test_a_ticker_needs_the_right_name(self):
        x = self.by(go())["Wrong Name"]
        self.assertEqual((x["cik"], x["layers"]), (None, [4]))

    def test_one_form_is_one_source(self):
        by = self.by(go())
        self.assertEqual((by["Young AI, Inc."]["layers"], by["Young AI, Inc."]["apart"], by["Old Labs LLC"]["layers"]), ([1, 3], 1, [1]))

    def test_owner_can_hide_and_approve(self):
        c.review = lambda: {"approved": ["TSM"], "hidden": ["Young AI", "MU"]}
        by = self.by(go())
        self.assertFalse({"Young AI, Inc.", "Micron"} & set(by))
        self.assertEqual((by["TSMC"]["review"], by["Old Labs LLC"]["review"]), ("approved", "new"))

    def test_signals_stay_half_a_year(self):
        first = go()
        empty = dict(filed=None, raised=None, patented=None, spreading=None, short=None)
        self.assertEqual(self.by(go(first, NOW + timedelta(days=60), **empty))["Micron"]["layers"], [1, 4])
        self.assertEqual(go(first, NOW + timedelta(days=200), **empty)["companies"], [])
        self.assertEqual(len(go(first)["companies"]), len(first["companies"]))

    def test_without_the_list_the_last_good_one_is_used(self):
        def down(url):
            raise SourceError("down")
        cache = {}
        c.run(None, filed=FILED, cache=cache, now=NOW, get=lambda u: SEC)
        out = c.run(None, short=SHORT, cache=cache, now=NOW, get=down)
        self.assertEqual((out["sources"]["listed"]["status"], self.by(out)["TSMC"]["ticker"]), ("source_error", "TSM"))
        self.assertTrue(any(e["kind"] == "error" for e in activity.company_events(None, out)))

    def test_makers_are_asked_once(self):
        f, cache = Finder(), {}
        for _ in range(2):
            c.run(None, spreading=SPREAD, model=f, cache=cache, now=NOW, get=lambda u: SEC)
        self.assertEqual(f.calls, 1)

    def test_supervisor(self):
        out = json.loads(json.dumps(go()))
        record = lambda url: json.dumps({"name": "X", "tickers": [{1: "MU", 2: "TSM", 3: "GOOGL", 4: "DE"}[int(url[-15:-5])]]}).encode()

        def check(data):
            n = s.Notes()
            s.check_companies(n, data, [FILED, RAISED, PATENTS, SPREAD, SHORT], record, lambda rows, k: rows[:k])
            return [r["status"] for r in n.rows]
        self.assertEqual(check(out), [s.PASS] * 3)
        for x in out["companies"]:
            x["ticker"] = "ZZZ" if x["ticker"] else ""
            for g in x["signals"]:
                g["url"] = g["url"] and "https://invented.com"
            x["layers"] = [2]
        self.assertEqual(check(out), [s.FAIL] * 3)


if __name__ == "__main__":
    unittest.main()
