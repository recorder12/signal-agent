import json, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from signal_agent import report, supervisor as s
from signal_agent.models import ModelError, Reply
from test_layer_1 import run_layer

NOW = datetime(2026, 12, 23, 13, tzinfo=timezone.utc)
SHORT = {"bottlenecks": [{"name": "Memory chips", "plain": "Store data", "places": ["companies"], "way": "worse", "said_by": 19, "numbers": []}], "starting": []}
FIRMS = {"companies": [{"name": "Chip Co", "ticker": "CHP", "layers": [1, 4], "apart": 2, "does": "", "signals": [{"layer": 4, "kind": "Supplier", "text": "Makes memory chips."}, {"layer": 1, "kind": "Patents", "text": "709 patent applications."}]}]}


class Writer:
    """Answers by the kind of question. `title` and `updates` can be a list, one for each try."""

    def __init__(self, **k):
        self.k, self.asked = k, []

    def ask(self, rules, content, limit=0):
        self.asked.append(content)
        if rules.startswith("You translate"):
            rows = json.loads(content.split("\n")[1])
            return Reply(json.dumps({"rows": [{"n": r["n"], "ko": self.k.get("ko", lambda t: "한국어 " + t)(r["text"])} for r in rows]}), "m")
        if rules.startswith("You write one chapter"):
            title = self.k.get("title", "Counts moved")
            title = title.pop(0) if isinstance(title, list) else title
            four = "<layer>4" in content
            return Reply(json.dumps({"title": title, "updates": ["19 companies report it." if four else "World Model reached 240 papers. It grew 999% in Asia. Sales doubled."], "changes": ["It is new."]}), "m")
        return Reply(json.dumps({"headline": "Two layers meet", "summary": ["Memory is short."], "trends": [{"title": "Memory", "text": "19 companies report it.", "layers": [1, 4, 9]}, {"title": "Up 888%", "text": "Fine.", "layers": [1]}],
                                 "companies": [{"name": "Chip Co", "why": "It filed 709 applications."}, {"name": "Invented Co", "why": "It is great."}], "doubts": ["One source."], "watch": ["Prices."]}), "m")


class Checker:
    def __init__(self, bad=("Sales doubled.",), broken=False):
        self.bad, self.broken = bad, broken

    def ask(self, rules, content, limit=0):
        if self.broken:
            raise ModelError("x")
        rows = json.loads(content.split("<sentences>\n")[1].split("\n</sentences>")[0])
        return Reply(json.dumps({"unsupported": [{"n": r["n"], "why": "no"} for r in rows if r["text"] in self.bad]}), "m")


class Searcher:
    def search(self, rules, content, searches=3, limit=0):
        fact = "19 companies report it." if "Memory" in content else "World Model reached 240 papers."
        return Reply(json.dumps({"views": [{"view": "Phone makers may suffer first.", "because": fact, "background": "Makers move to better paid parts.", "source": "https://a.com"},
                                           {"view": "It may grow by 555%. Prices could stay high.", "because": fact, "background": "It is so.", "source": "https://made-up.com"},
                                           {"view": "Nobody knows.", "because": "It rose by 123456.", "background": "", "source": ""}]}), "m"), {"https://a.com": "A page"}


def facts():
    return report.facts(run_layer(), None, short=SHORT, listed=FIRMS)


def write(data=None, writer=None, checker=None, searcher=None):
    return report.write(data or facts(), writer or Writer(), checker or Checker(), searcher, NOW, lambda x: None)


class Chapters(unittest.TestCase):
    def test_one_chapter_for_each_layer_with_data(self):
        r = write()
        self.assertEqual(([c["layer"] for c in r["chapters"]], [m["layer"] for m in r["missing"]]), ([1, 4], [2, 3]))
        self.assertEqual(r["id"], "2026-W51")

    def test_wrong_numbers_and_unsupported_sentences_are_removed(self):
        r = write()
        self.assertEqual(r["chapters"][0]["updates"], ["World Model reached 240 papers."])
        self.assertEqual(r["check"]["removed"], 2)
        self.assertNotIn("888", json.dumps(r["trends"]))

    def test_a_number_of_another_layer_does_not_count(self):
        r = write(writer=Writer(title=["Up 19 now", "Counts moved", "Counts moved"]))  # 19 stands in layer 4 only
        self.assertEqual(r["chapters"][0]["title"], "Counts moved")

    def test_a_failed_chapter_does_not_stop_the_others(self):
        r = write(writer=Writer(title=["Up 777%", "Up 778%", "Fine"]))
        self.assertEqual([c["layer"] for c in r["chapters"]], [4])
        self.assertIn("did not pass", r["missing"][0]["why"])

    def test_second_model_down_is_said(self):
        self.assertFalse(write(checker=Checker(broken=True))["check"]["second_model"])

    def test_only_companies_of_the_layers(self):
        c = write()["companies"]
        self.assertEqual([(x["name"], x["ticker"], x["layers"]) for x in c], [("Chip Co", "CHP", [1, 4])])
        self.assertEqual(write()["trends"][0]["layers"], [1, 4])

    def test_views_are_apart_and_need_a_fact_and_a_found_page(self):
        v = write(searcher=Searcher())["chapters"][1]["insights"]
        self.assertEqual([x["view"] for x in v], ["Phone makers may suffer first.", "Prices could stay high."])
        self.assertEqual((v[0]["source"]["url"], "source" in v[1]), ("https://a.com", False))


class Changes(unittest.TestCase):
    def test_new_gone_and_different(self):
        now = facts()
        before = json.loads(json.dumps(now)) | {"week_through": "2026-12-13"}
        before["shortages"]["running_short"] = [{"product": "Memory chips", "companies_that_report_the_shortage": 14}, {"product": "Copper"}]
        out = report.changes(now, before)[4]["running_short"]
        self.assertEqual((out["gone"], out["different"]), (["Copper"], [{"product": "Memory chips", "companies_that_report_the_shortage": {"before": 14, "now": 19}}]))
        self.assertEqual(report.changes(now, before)[1]["keywords_rising_in_4_weeks"], "No change.")
        self.assertIn("nothing to compare", report.changes(now, None)[1]["compared_with"])

    def test_a_report_is_never_overwritten(self):
        self.assertEqual([report.new_id("2026-W51", t) for t in (set(), {"2026-W51"}, {"2026-W51", "2026-W51-r2"})], ["2026-W51", "2026-W51-r2", "2026-W51-r3"])


class Korean(unittest.TestCase):
    def test_changed_numbers_stay_english(self):
        r = write()
        ko = report.korean(r, Writer(ko=lambda t: "한국어 " + t.replace("240", "24000")))
        self.assertNotIn("World Model reached 240 papers.", ko)
        self.assertEqual(ko["19 companies report it."], "한국어 19 companies report it.")

    def test_one_broken_text_does_not_stop_the_others(self):
        class Breaks(Writer):
            def ask(self, rules, content, limit=0):
                if "Prices." in content and content.count('"n"') > 1:
                    raise ModelError("cut off")
                return super().ask(rules, content, limit)
        r = write()
        self.assertEqual(set(report.korean(r, Breaks())), set(report._words(r)) - {"World Model reached 240 papers.x"})

    def test_both_pdfs(self):
        if not Path("/usr/share/fonts/truetype/nanum/NanumGothic.ttf").exists():
            self.skipTest("no Korean font here")
        r = write(searcher=Searcher()) | {"figures": []}
        r["ko"] = report.korean(r, Writer())
        for lang in ("en", "ko"):
            path = Path(tempfile.mkdtemp()) / "r.pdf"
            report.pdf(r, path, lang)
            self.assertGreater(path.stat().st_size, 5000)


class Supervisor(unittest.TestCase):
    def test_reads_the_data_the_report_was_written_from(self):
        path = Path(tempfile.mkdtemp()) / "r.pdf"
        path.write_bytes(b"%PDF" + b"x" * 6000)
        data, r = facts(), write()

        def look(now_facts, saved, hours, latest=r):
            n = s.Notes()
            s.check_report(n, latest, now_facts, path, saved, [(NOW + timedelta(hours=hours)).isoformat()])
            return [x["status"] for x in n.rows]
        saved = data | {"changes": {"1": "a"}, "figures": []}
        self.assertEqual(look(data, saved, -5), [s.PASS] * 3)
        self.assertEqual(look(data | {"x": 1}, saved, -5)[-1], s.FAIL)
        self.assertEqual(look(data | {"x": 1}, saved, 5), [s.PASS] * 2)  # a source ran later, so nothing can be compared
        self.assertEqual(look(data, saved, -5, r | {"watch": ["It was 4711."]})[1], s.FAIL)

    def test_a_lost_report_is_found(self):
        n = s.Notes()
        s.check_reports_saved(n, {"a"}, {"a", "b"})
        s.check_reports_saved(n, {"a", "b"}, {"b"})
        self.assertEqual([x["status"] for x in n.rows], [s.FAIL, s.PASS])


if __name__ == "__main__":
    unittest.main()
