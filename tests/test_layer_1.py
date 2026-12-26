import json, unittest
from datetime import date, datetime, timezone

from signal_agent import activity, arxiv, layer_1, sec
from signal_agent import crosscheck as cc
from signal_agent.models import ModelError, Reply
from signal_agent.web import SourceError

FEED = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom" xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
<opensearch:totalResults>%d</opensearch:totalResults>%s</feed>"""
ENTRY = "<entry><id>http://arxiv.org/abs/%s</id><title>%s</title><summary>%s</summary><published>2026-12-20T01:00:00Z</published></entry>"
NOW = datetime(2026, 12, 26, 11, tzinfo=timezone.utc)
quiet = lambda s: None


class ArxivTests(unittest.TestCase):
    def test_reads_a_feed_and_the_query_is_complete(self):
        urls = []
        def get(url):
            urls.append(url)
            return (FEED % (7, ENTRY % ("1", "Silicon  photonics\n link", "Fast."))).encode()
        total, rows = arxiv.query("x", 0, 3, get, quiet)
        self.assertEqual((total, rows[0]["title"], rows[0]["url"]), (7, "Silicon photonics link", "https://arxiv.org/abs/1"))
        self.assertIn("sortBy=submittedDate", urls[0])

    def test_empty_page_with_results_is_retried_then_an_error(self):
        pages = [FEED % (5, ""), FEED % (5, ENTRY % ("1", "t", "s"))]
        self.assertEqual(arxiv.query("x", 0, 1, lambda u: pages.pop(0).encode(), quiet)[0], 5)
        with self.assertRaises(SourceError):
            arxiv.query("x", 0, 1, lambda u: (FEED % (5, "")).encode(), quiet)

    def test_no_results_is_zero_not_an_error(self):
        self.assertEqual(arxiv.query("x", 0, 1, lambda u: (FEED % (0, "")).encode(), quiet), (0, []))

    def test_error_page_and_html_are_errors(self):
        for page in ("<html>busy", (FEED % (1, ENTRY % ("x", "Error", "bad"))).replace("arxiv.org/abs/x", "arxiv.org/api/errors#x")):
            with self.assertRaises(SourceError):
                arxiv.query("x", 0, 1, lambda u: page.encode(), quiet)

    def test_missing_papers_are_an_error(self):
        with self.assertRaises(SourceError):
            arxiv.all_papers((date(2026, 1, 1), date(2026, 1, 7)),
                             lambda s, start, n: (100, [{"url": "same"}] * 50))

    def test_rising_phrase_is_found_and_known_ones_are_not(self):
        def make(text, n, tag):
            return [{"title": "Paper", "text": text, "url": f"{tag}{i}"} for i in range(n)]
        common = make("Neural network training.", 400, "c")
        base = arxiv.phrase_counts(common)
        latest = common + make("Tactile glove sensing, and world model.", 20, "n")
        found = [r["phrase"] for r in arxiv.rising(arxiv.phrase_counts(latest), [base] * 3, ["world model"], latest)]
        self.assertTrue(any("tactile glove" in p for p in found))
        self.assertFalse(any("world model" in p or "neural" in p for p in found))


class SecTests(unittest.TestCase):
    HIT = {"_id": "0001-26-000001:doc.htm", "_source": {"ciks": ["0000012345"], "form": "10-Q", "file_date": "2026-12-01",
           "display_names": ["ACME PHOTONICS INC.  (ACME)  (CIK 0000012345)"]}}

    def test_search_reads_hits(self):
        reply = json.dumps({"hits": {"total": {"value": 9}, "hits": [self.HIT, {"_id": "broken"}]}}).encode()
        total, rows = sec.search("x", (date(2026, 1, 1), date(2026, 1, 2)), lambda u: reply, quiet)
        self.assertEqual((total, len(rows), rows[0]["company"]), (9, 1, "ACME PHOTONICS INC."))
        self.assertEqual(rows[0]["url"], "https://www.sec.gov/Archives/edgar/data/12345/000126000001/doc.htm")

    def test_unknown_layout_is_an_error(self):
        with self.assertRaises(SourceError):
            sec.search("x", (date(2026, 1, 1),) * 2, lambda u: b"{}", quiet)

    def test_passage_is_real_text(self):
        doc = "<p>" + "word " * 200 + "our co&#8209;x <b>Co-Packaged</b> optics line grew " + "tail " * 200 + "</p>"
        text = sec.passage(doc, "co-packaged optics")
        self.assertIn("Co-Packaged optics line grew", text)
        self.assertLess(len(text), 600)
        self.assertIsNone(sec.passage(doc, "liquid cooling"))

    def test_one_passage_per_company(self):
        f = {"company": "A", "cik": "1", "form": "8-K", "date": "d", "url": "https://x/a.htm"}
        found = sec.evidence([f, f, {**f, "cik": "2"}], "lidar", 3, lambda u: b"we sell lidar units", quiet)
        self.assertEqual(len(found), 2)


class Model:
    def __init__(self, name, signal=True, error=None):
        self.model, self.signal, self.error, self.calls = name, signal, error, 0

    def ask(self, instructions, content, max_output_tokens=4096):
        self.calls += 1
        if self.error:
            raise self.error
        rows = json.loads(content.split("<evidence>\n")[1].split("\n</evidence>")[0])
        return Reply(json.dumps({"verdicts": [
            {"id": r["id"], "is_signal": self.signal, "stage": "early", "reason": "Grew.",
             "quote": next(e["text"][:40] for e in r["evidence"] if e["kind"] != "count")} for r in rows]}), self.model)


class LayerTests(unittest.TestCase):
    themes = layer_1.THEMES

    def rows(self, up="lidar"):
        return {t["id"]: layer_1.movement(80 if t["id"] == up else 40, 120, 1 / 3) for t in self.themes}

    def run_layer(self, checker, previous=None, now=NOW, **broken):
        steps = {"papers": lambda: {"themes": self.rows()},
                 "filings": lambda: {"themes": {}, "hits": {}},
                 "discovery": lambda: {"phrases": []}} | broken
        original = arxiv.query
        gather = layer_1.gather.__defaults__
        layer_1.gather.__defaults__ = (lambda *a: (1, [{"title": "Lidar on a chip that works", "text": "Text of it.", "url": "u"}]), lambda h, p: [])
        try:
            return layer_1.run(previous, checker, now=now, steps=steps)
        finally:
            layer_1.gather.__defaults__ = gather
            arxiv.query = original

    def test_themes_file_is_sound(self):
        self.assertEqual(len({t["id"] for t in self.themes}), len(self.themes))
        self.assertEqual(len({t["domain"] for t in self.themes}), 6)

    def test_holiday_drop_is_not_a_fall(self):
        # Half the papers everywhere, so half in this theme too.
        count = lambda terms, span: {28: (5000, 10), 84: (30000, 60)}[(span[1] - span[0]).days + 1][terms is not None]
        r = layer_1.papers(NOW.date(), self.themes[:1], count)["themes"][self.themes[0]["id"]]
        self.assertEqual((r["change_pct"], layer_1.moved(r, 10)), (0.0, False))

    def test_only_real_moves_are_judged(self):
        self.assertEqual([t["id"] for t in layer_1.pick(self.themes, self.rows(), {})], ["lidar"])
        self.assertFalse(layer_1.moved(layer_1.movement(4, 0, 1), 5))
        self.assertTrue(layer_1.moved(layer_1.movement(8, 0, 1), 5))

    def test_two_models_judge_and_one_source_kind_is_unconfirmed(self):
        out = self.run_layer(cc.CrossChecker(Model("g"), Model("c")))
        r = out["checked"]["lidar"]
        self.assertEqual((r["tag"], r["level"]), (cc.AGREED, "Unconfirmed"))
        json.dumps(out)

    def test_models_down_keeps_the_counts(self):
        out = self.run_layer(cc.CrossChecker(Model("g", error=ModelError("503")), Model("c")))
        self.assertEqual(out["checked"]["lidar"]["tag"], cc.NO_RESULT)
        self.assertEqual(out["papers"]["themes"]["lidar"]["now"], 80)
        titles = [e["title"] for e in activity.layer_1_events(None, out)]
        self.assertIn("1 themes could not be judged", titles)

    def test_failed_source_keeps_old_data_and_judges_nothing_old(self):
        def fail():
            raise SourceError("down")
        first = self.run_layer(cc.CrossChecker(Model("g"), Model("c")))
        model = Model("g")
        again = self.run_layer(cc.CrossChecker(model, Model("c")), first, NOW.replace(hour=15), papers=fail, filings=fail)
        self.assertEqual((model.calls, again["checked"], again["papers"]), (0, first["checked"], first["papers"]))
        self.assertEqual(again["sources"]["papers"]["status"], "source_error")
        self.assertEqual([e["kind"] for e in activity.layer_1_events(first, again)], ["error", "error"])

    def test_same_result_is_not_announced_twice(self):
        checker = cc.CrossChecker(Model("g"), Model("c"))
        first = self.run_layer(checker)
        self.assertEqual([e["kind"] for e in activity.layer_1_events(None, first)], ["change", "check"])
        self.assertEqual([e["kind"] for e in activity.layer_1_events(first, self.run_layer(checker, first))], ["check"])

    def test_count_is_neither_a_quote_nor_a_source_kind(self):
        c = cc.Candidate("a", "A", [{"kind": "count", "text": "Papers: 80 in the last 28 days"}])
        self.assertFalse(cc.quote_exists("Papers: 80 in the last 28 days", c))

    def test_baseline_weeks_are_read_once(self):
        store, reads = {}, []
        def read(span):
            reads.append(span)
            return [{"title": "Paper", "text": "Some words.", "url": str(i)} for i in range(20)]
        layer_1.discover(NOW.date(), store, self.themes, read)
        layer_1.discover(NOW.date(), store, self.themes, read)
        self.assertEqual((len(store), len(reads)), (3, 5))


if __name__ == "__main__":
    unittest.main()
