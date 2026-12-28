import json, unittest, urllib.parse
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


def item(name, *listings, **more):
    claim = lambda x, code, end: {"mainsnak": {"datavalue": {"value": {"id": x}}}, "rank": "normal", "qualifiers": {"P249": [{"datavalue": {"value": code}}]} | ({"P582": [{}]} if end else {})}
    return {"labels": {"en": {"value": name}}, "aliases": {}, "claims": {"P414": [claim(*x) for x in listings]} | more}


WIKI = {"Q1": item("Samsung SDI Hungary", ("Q495372", "999999", False)), "Q2": item("Samsung SDI", ("Q171240", "SDI", False), ("Q495372", "006400", False)),
        "Q3": item("Gone Motor", ("Q217475", "1111", True)), "Q4": item("Dead Motor", ("Q217475", "2222", False), P576=[{}])}


def web(url):
    """The SEC list, or Wikidata."""
    if "wikidata" not in url:
        return SEC
    if "EntityData" in url:
        number = url.rsplit("/", 1)[1][:-5]
        return json.dumps({"entities": {number: WIKI[number]}}).encode()
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    if q["action"] == ["wbsearchentities"]:
        return json.dumps({"search": [{"id": k} for k, v in WIKI.items() if v["labels"]["en"]["value"].lower().startswith(q["search"][0])]}).encode()
    return json.dumps({"entities": {k: WIKI[k] for k in q["ids"][0].split("|")}}).encode()


def filers(*names):
    return {"through": "2026-12-24", "companies": {"quarter": [{"name": n, "now": 471, "change": 43.2, "yoy": 8.8} for n in names]}}


def go(before=None, now=NOW, get=web, **k):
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

    def test_listings_outside_the_us(self):
        out = c.run(None, patented=filers("Samsung SDI Co., Ltd.", "Gone Motor Co., Ltd.", "Dead Motor Co.", "MACRONIX International Co., Ltd."), raised=RAISED, cache={}, now=NOW, get=web)
        by = self.by(out)
        sdi = by["Samsung SDI Co., Ltd."]
        self.assertEqual((sdi["listed"], sdi["ticker"], sdi["exchange"]), (True, "006400.KR", "Korea Exchange"))
        self.assertTrue(by["MACRONIX International Co., Ltd."]["listed"])
        self.assertEqual([by[n]["listed"] for n in ("Gone Motor Co., Ltd.", "Dead Motor Co.", "Young AI, Inc.")], [False] * 3)

    def test_wikidata_is_asked_once_and_kept_when_it_is_down(self):
        cache, asked = {}, []

        def get(url):
            asked.append(url)
            if len(asked) > 4:
                raise SourceError("down")
            return web(url)
        first = c.run(None, patented=filers("Samsung SDI Co., Ltd."), cache=cache, now=NOW, get=get)
        second = c.run(first, patented=filers("Samsung SDI Co., Ltd."), cache=cache, now=NOW, get=get)
        self.assertEqual(sum("wikidata" in u for u in asked), 2)
        later = c.run(second, patented=filers("Samsung SDI Co., Ltd."), cache=cache, now=NOW + timedelta(days=40), get=get)
        self.assertEqual((later["sources"]["abroad"]["status"], later["companies"][0]["ticker"]), ("source_error", "006400.KR"))
        self.assertTrue(any("outside the US" in e["title"] for e in activity.company_events(second, later)))

    def test_a_count_is_shown_once(self):
        first = c.run(None, patented=filers("Samsung SDI Co., Ltd."), cache={}, now=NOW, get=web)
        again = c.run(first, patented=filers("Samsung SDI Co., Ltd."), cache={}, now=NOW, get=web)
        self.assertEqual(len(again["companies"][0]["signals"]), 1)

    def test_holding_companies_fit_the_shorter_name(self):
        rows = [(1, "SYY", "Sysco Holdings Corp"), (2, "BABA", "Alibaba Group Holding Ltd"), (3, "AAA", "Vision Holdings Inc"), (4, "BBB", "Vision Holding Corp")]
        found = c.Listed(json.dumps({str(k): {"cik_str": k, "ticker": t, "title": n} for k, t, n in rows}).encode())
        self.assertEqual([found.find(n) for n in ("Sysco Corp", "Alibaba Group", "Vision Inc")], [1, 2, None])

    def test_makers_are_asked_once(self):
        f, cache = Finder(), {}
        for _ in range(2):
            c.run(None, spreading=SPREAD, model=f, cache=cache, now=NOW, get=lambda u: SEC)
        self.assertEqual(f.calls, 1)

    def test_supervisor(self):
        out = json.loads(json.dumps(go(patented=PATENTS | {"companies": {"quarter": PATENTS["companies"]["quarter"] + filers("Samsung SDI Co., Ltd.")["companies"]["quarter"]}})))
        record = lambda url: web(url) if "wikidata" in url else json.dumps({"name": "X", "tickers": [{1: "MU", 2: "TSM", 3: "GOOGL", 4: "DE"}[int(url[-15:-5])]]}).encode()

        def check(data):
            n = s.Notes()
            s.check_companies(n, data, [FILED, RAISED, PATENTS, SPREAD, SHORT], record, lambda rows, k: rows[:k])
            return [r["status"] for r in n.rows]
        self.assertEqual(check(out), [s.PASS] * 4)
        for x in out["companies"]:
            x["ticker"] = "ZZZ" if x["ticker"] else ""
            for g in x["signals"]:
                g["url"] = g["url"] and "https://invented.com"
            x["layers"] = [2]
        self.assertEqual(check(out), [s.FAIL] * 4)


if __name__ == "__main__":
    unittest.main()
