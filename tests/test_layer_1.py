import json, tempfile, unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from signal_agent import activity, arxiv, layer_1, papers, phrases, report, sec, trends
from signal_agent import crosscheck as cc
from signal_agent.models import ModelError, Reply
from signal_agent.web import SourceError

TODAY = date(2026, 12, 26)
NOW = datetime(2026, 12, 26, 11, tzinfo=timezone.utc)
quiet = lambda s: None
RECORD = """<record><header><identifier>oai:arXiv.org:{id}</identifier><datestamp>2026-12-24</datestamp></header><metadata>
<arXivRaw xmlns="http://arxiv.org/OAI/arXivRaw/"><id>{id}</id>
<version version="v1"><date>{v1}</date></version><version version="v2"><date>Thu, 24 Dec 2026 10:00:00 GMT</date></version>
<title>World  models</title><categories>cs.RO cs.CV</categories><abstract> Text. </abstract></arXivRaw></metadata></record>"""


def feed(body, token=""):
    return f"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><ListRecords>{body}<resumptionToken>{token}</resumptionToken></ListRecords></OAI-PMH>""".encode()


class Recent:
    def __init__(self):
        self.p = {}

    def add(self, rows):
        for r in rows:
            self.p.setdefault(r["id"], r)

    def week(self, w):
        return [p for p in self.p.values() if trends.monday(date.fromisoformat(p["created"])).isoformat() == w]

    def forget_before(self, w):
        self.p = {k: p for k, p in self.p.items() if p["created"] >= w}


class ArxivTests(unittest.TestCase):
    def test_first_version_date_counts_not_the_edit(self):
        old = RECORD.format(id="1703.10053", v1="Wed, 29 Mar 2017 14:10:01 GMT")
        page = next(arxiv.changed(TODAY, get=lambda u: feed(old), sleep=quiet))
        self.assertEqual(page[0], {"id": "1703.10053", "created": "2017-03-29", "category": "cs.RO", "title": "World models", "text": "Text."})

    def test_pages_are_followed_and_deleted_records_skipped(self):
        r = RECORD.format(id="1", v1="Tue, 1 Dec 2026 00:00:00 GMT")
        gone = '<record><header status="deleted"><identifier>x</identifier></header></record>'
        urls, replies = [], [feed(r + gone, "abc"), feed(r)]
        pages = list(arxiv.changed(TODAY, get=lambda u: urls.append(u) or replies.pop(0), sleep=quiet))
        self.assertEqual([len(p) for p in pages], [1, 1])
        self.assertIn("resumptionToken=abc", urls[1])

    def test_no_new_papers_is_not_an_error_but_a_bad_reply_is(self):
        wrap = lambda e: f'<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">{e}</OAI-PMH>'.encode()
        self.assertEqual(list(arxiv.changed(TODAY, get=lambda u: wrap('<error code="noRecordsMatch"/>'), sleep=quiet)), [])
        for bad in (wrap('<error code="badArgument">x</error>'), wrap(""), b"<html>busy"):
            with self.assertRaises(SourceError):
                list(arxiv.changed(TODAY, get=lambda u: bad, sleep=quiet))


class PhraseTests(unittest.TestCase):
    def test_extract(self):
        found = phrases.extract("World Models for Robots", "We use $x^2$ KV caches and the Internet of Things. See https://github.com/a.")
        self.assertLessEqual({"world model", "kv cache", "internet of thing"}, found)
        self.assertFalse({"models for robot", "github", "the internet"} & found)
        both = [phrases.extract("", s) for s in ("A language-model for on-policy distillation", "A language model for on-policy distillation")]
        self.assertEqual(both[0], both[1])
        self.assertLessEqual({"language model", "on policy distillation", "on policy"}, both[0])
        self.assertNotIn("on policy", phrases.extract("", "based on policy"))
        self.assertLessEqual({"qwen3.5-9b", "gpt-6 astra", "vision language action model", "co design"},
                             phrases.extract("", "Qwen3.5-9B and GPT-6-Astra are vision-language-action models. Co-design."))
        self.assertEqual([phrases.singular(w) for w in ("llms", "physics", "analysis", "batteries", "lens", "glass")],
                         ["llm", "physics", "analysis", "battery", "lens", "glass"])

    def test_a_paper_counts_a_phrase_once(self):
        s = phrases.week_stats([{"title": "Lidar", "text": "Lidar lidar.", "category": "cs.RO"}] * 3)
        self.assertEqual((s["counts"]["lidar"], s["by_category"]), (3, {"cs.RO": 3}))


def history(end, weeks=trends.NEEDED, now_boost=1):
    out = {}
    for i in range(weeks):
        k = (end - timedelta(weeks=i)).isoformat()
        out[k] = {"papers": 1000, "by_category": {"cs.RO": 100, "cs.CV": 200 if i < 4 else 100},
                  "counts": {"steady thing": 100, "world model": 60 if i < 4 else 20, "old idea": 10 if i < 4 else 40}}
    return out


class TrendTests(unittest.TestCase):
    end = trends.last_full_week(TODAY)

    def test_periods_are_complete_weeks(self):
        self.assertEqual(self.end, date(2026, 12, 14))
        self.assertEqual(trends.last_full_week(date(2026, 12, 30)), date(2026, 12, 21))
        s = trends.spans(self.end)
        self.assertEqual({p: (len(v["now"]), len(v["before"])) for p, v in s.items()}, {"week": (1, 4), "month": (4, 4), "quarter": (13, 13), "year": (52, 52)})
        self.assertEqual(s["month"]["year_ago"][0], "2025-12-15")
        self.assertFalse(set(s["year"]["now"]) & set(s["year"]["before"]))
        self.assertLessEqual({w for p in s.values() for v in p.values() for w in v}, set(trends.weeks_back(self.end, 0, trends.NEEDED)))

    def test_rise_fall_and_steady(self):
        k = trends.keywords(history(self.end), self.end)["month"]
        self.assertEqual([(r["phrase"], r["change"], r["yoy"]) for r in k["rising"]], [("world model", 200.0, 200.0)])
        self.assertEqual([r["phrase"] for r in k["falling"]], ["old idea"])

    def test_fewer_papers_everywhere_is_not_a_fall(self):
        h = history(self.end)
        for i in range(4):
            w = h[(self.end - timedelta(weeks=i)).isoformat()]
            w["papers"], w["counts"] = 500, {"steady thing": 50, "world model": 10, "old idea": 20}
        k = trends.keywords(h, self.end)["month"]
        self.assertEqual((k["rising"], k["falling"]), ([], []))

    def test_categories(self):
        rows = {c["code"]: c for c in trends.categories(history(self.end), self.end, {"cs.CV": "Computer Vision"})}
        self.assertEqual(rows["cs.CV"]["periods"]["month"], {"now": 800, "before": 400.0, "change": 100.0, "year_ago": 400, "yoy": 100.0})
        self.assertEqual((rows["cs.CV"]["name"], rows["ALL"]["periods"]["year"]["now"]), ("Computer Vision", 52000))

    def test_parts_of_a_name_are_one_row(self):
        row = lambda p, n: {"phrase": p, "now": n, "before": 1}
        rows = [row("gaussian splatting", 90), row("splatting", 100), row("3d gaussian splatting", 40), row("lidar", 5)]
        self.assertEqual([r["phrase"] for r in trends.distinct(rows, 9)], ["gaussian splatting", "lidar"])
        rows = [row("model", 900), row("world model", 90), row("flow model", 80)]
        self.assertEqual(len(trends.distinct(rows, 9)), 3)
        rows = [row("nancy grace roman", 16), row("grace roman space", 16), row("roman space telescope", 17), row("space weather", 9)]
        self.assertEqual([r["phrase"] for r in trends.distinct(rows, 9)], ["roman space telescope", "space weather"])


class PaperStoreTests(unittest.TestCase):
    def paper(self, i, day):
        return {"id": str(i), "created": day, "category": "cs.RO", "title": "Lidar", "text": "Lidar."}

    def test_update_recounts_without_double_counting(self):
        recent, weeks = Recent(), {}
        meta = {"state": {"updated": "2026-12-24", "recent_from": "2026-11-16", "rules": phrases.rules()}, "vocabulary": ["lidar"]}
        page = [self.paper(i, "2026-12-21") for i in range(5)] + [self.paper(99, "2017-03-29")]
        read = lambda start: [page]
        papers.update(TODAY, recent, weeks, meta, None, read)
        papers.update(TODAY, recent, weeks, meta, None, read)
        self.assertEqual({k: v["papers"] for k, v in weeks.items()}, {"2026-12-21": 5})
        self.assertEqual(meta["state"]["updated"], "2026-12-26")

    def test_update_needs_history(self):
        with self.assertRaises(SourceError):
            papers.update(TODAY, Recent(), {}, {}, None, lambda s: [])

    def test_counts_under_other_rules_are_never_mixed(self):
        meta = {"state": {"updated": "2026-12-24", "recent_from": "2026-11-16", "rules": "old"}, "vocabulary": [], "fields": []}
        weeks = {}
        with self.assertRaisesRegex(SourceError, "rules changed"):
            papers.update(TODAY, Recent(), weeks, meta, {}, lambda s: [[self.paper(1, "2026-12-21")]])
        self.assertEqual(weeks, {})

    def test_history_from_an_older_version_is_named_not_a_crash(self):
        meta = {"state": {"updated": "2026-12-24", "recent_from": "2026-11-16", "rules": phrases.rules()}, "vocabulary": []}
        with self.assertRaisesRegex(SourceError, "Load history"):
            papers.update(TODAY, Recent(), {}, meta, {}, lambda s: [])

    def test_history_load_dedupes_and_resumes(self):
        folder, calls = Path(tempfile.mkdtemp()), []
        first = trends.monday(TODAY) - timedelta(weeks=papers.YEARS_BACK)
        rows = [self.paper(n, (first + timedelta(days=n * 7 // 3)).isoformat()) for n in range((papers.YEARS_BACK + 1) * 3 - 1)]
        rows = [r for r in rows if r["created"] <= TODAY.isoformat()]

        def read(a, b):
            calls.append((a, b))
            # An edited paper comes back in the last month too.
            return [[r for r in rows if a.isoformat() <= r["created"] <= (b or TODAY).isoformat()] + ([rows[0]] if b is None else [])]
        box = lambda: {"recent": Recent(), "weeks": {}, "meta": {}}
        self.assertFalse(papers.load_history(TODAY, folder, **box(), hours=-1, read=read))
        self.assertEqual(calls, [])
        out = box()
        self.assertTrue(papers.load_history(TODAY, folder, **out, read=read, workers=1))
        self.assertEqual(sum(w["papers"] for w in out["weeks"].values()), len(rows))
        self.assertIsNone(calls[-1][1])
        done = len(calls)
        papers.load_history(TODAY, folder, **box(), read=read, workers=1)
        self.assertLessEqual(len(calls) - done, 3)


class FieldTests(unittest.TestCase):
    end = trends.last_full_week(TODAY)

    def test_four_words_count_the_same_with_and_without_hyphens(self):
        rows = [{"title": "", "text": x, "category": "cs.RO"} for x in ("The root-mean-square error fell.", "A root mean square error of 3.", "Root mean square errors.", "Four plain words here.")]
        whole, parts = phrases.count_week(rows, fields={"cs.RO": set()})
        self.assertEqual((whole["counts"]["root mean square error"], parts["cs.RO"]["counts"]["root mean square error"]), (3, 3))
        self.assertFalse(any(k.startswith("four plain") for k in whole["counts"]))
        # Known from the past: no hyphen is needed this week.
        self.assertEqual(phrases.count_week(rows[1:], {"root mean square error"})[0]["counts"]["root mean square error"], 2)

    def test_papers_count_in_their_field_and_its_group(self):
        rows = [{"title": "Tactile skin", "text": "", "category": c} for c in ("cs.RO", "cs.RO", "cs.CV", "quant-ph")]
        whole, parts = phrases.count_week(rows, fields={"cs": {"tactile skin"}, "cs.RO": {"tactile skin"}, "quant-ph": set()})
        self.assertEqual({f: (s["papers"], s["counts"].get("tactile skin")) for f, s in parts.items()},
                         {"cs": (3, 3), "cs.RO": (2, 2), "quant-ph": (1, None)})
        self.assertEqual(whole["counts"]["tactile skin"], 4)

    def field_weeks(self):
        return {k: {"cs.RO": {"papers": 100, "counts": {"tactile skin": 20 if i < 4 else 2, "robot": 50}}}
                for i, k in enumerate(trends.weeks_back(self.end, 0, trends.NEEDED))}

    def test_a_rise_only_in_one_field_is_found(self):
        saved = {}
        out = run_layer(fields=self.field_weeks(), save_fields=saved.update)
        row = saved["cs.RO"]["keywords"]["month"]["rising"][0]
        self.assertEqual((row["phrase"], row["now"], row["change"], len(row["weekly"])), ("tactile skin", 80, 900.0, 104))
        self.assertIsNone(row["everywhere"])
        self.assertEqual(out["fields"], [{"code": "cs.RO", "name": "cs.RO"}])
        self.assertFalse(any(r["phrase"] == "robot" for r in saved["cs.RO"]["keywords"]["month"]["rising"]))
        again = {}
        run_layer(out, fields=self.field_weeks(), save_fields=again.update, now=NOW.replace(hour=15))
        self.assertEqual(again, {})

    def test_missing_field_weeks_do_not_stop_the_rest(self):
        out = run_layer(fields={}, save_fields=lambda m: None)
        self.assertIn("by field are missing", out["papers"]["note"])
        self.assertEqual(out["sources"]["papers"]["status"], "ok")

    def test_load_and_update_fill_the_fields(self):
        first, size = trends.monday(TODAY) - timedelta(weeks=papers.YEARS_BACK), papers.FIELD_SIZE
        papers.FIELD_SIZE = 5
        try:
            rows = [{"id": f"{w}-{i}", "created": (first + timedelta(weeks=w)).isoformat(), "category": "cs.RO" if i < 6 else "math.GT", "title": "Tactile skin", "text": "."}
                    for w in range(papers.YEARS_BACK + 1) for i in range(8)]
            box = {"recent": Recent(), "weeks": {}, "meta": {}, "fields": {}}
            read = lambda a, b: [[r for r in rows if a.isoformat() <= r["created"] <= (b or TODAY).isoformat()]]
            papers.load_history(TODAY, Path(tempfile.mkdtemp()), **box, read=read, workers=1)
        finally:
            papers.FIELD_SIZE = size
        self.assertEqual(box["meta"]["fields"], ["cs", "cs.RO"])
        week = trends.monday(TODAY).isoformat()
        self.assertEqual(box["fields"][week]["cs.RO"], {"papers": 6, "counts": {"tactile": 6, "tactile skin": 6, "skin": 6}})
        extra = {"id": "new", "created": "2026-12-22", "category": "cs.RO", "title": "Tactile skin", "text": "."}
        papers.update(TODAY, **box, read=lambda s: [[extra]])
        self.assertEqual((box["fields"][week]["cs.RO"]["papers"], box["weeks"][week]["papers"]), (7, 9))


class SecTests(unittest.TestCase):
    HIT = {"_id": "0001-26-000001:doc.htm", "_source": {"ciks": ["0000012345"], "form": "10-Q", "file_date": "2026-12-01",
           "display_names": ["ACME PHOTONICS INC.  (ACME)  (CIK 0000012345)"]}}

    def test_search_reads_hits(self):
        reply = json.dumps({"hits": {"total": {"value": 9}, "hits": [self.HIT, {"_id": "broken"}]}}).encode()
        total, rows = sec.search("x", (TODAY, TODAY), lambda u: reply, quiet)
        self.assertEqual((total, len(rows), rows[0]["company"]), (9, 1, "ACME PHOTONICS INC."))
        with self.assertRaises(SourceError):
            sec.search("x", (TODAY, TODAY), lambda u: b"{}", quiet)

    def test_passage_is_real_text(self):
        doc = "<p>" + "word " * 200 + "our <b>Co-Packaged</b> optics line grew " + "tail " * 200 + "</p>"
        self.assertIn("Co-Packaged optics line grew", sec.passage(doc, "co-packaged optics"))
        self.assertIsNone(sec.passage(doc, "liquid cooling"))


class Model:
    def __init__(self, name, error=None):
        self.model, self.error, self.calls = name, error, 0

    def ask(self, instructions, content, max_output_tokens=4096):
        self.calls += 1
        if self.error:
            raise self.error
        if "<phrases>" in content:
            rows = json.loads(content.split("<phrases>\n")[1].split("\n</phrases>")[0])
            return Reply(json.dumps({"rows": [{"phrase": r["phrase"], "keep": True, "name": r["phrase"].title(), "kind": "method", "plain": "A thing."} for r in rows]}), self.model)
        rows = json.loads(content.split("<evidence>\n")[1].split("\n</evidence>")[0])
        return Reply(json.dumps({"verdicts": [{"id": r["id"], "is_signal": True, "stage": "early", "reason": "Grew.",
                                               "quote": r["evidence"][0]["text"][:40]} for r in rows]}), self.model)


def run_layer(previous=None, model=None, checker=None, now=NOW, update=lambda *a: 7, **more):
    end, recent = trends.last_full_week(now.date()), Recent()
    recent.add([{"id": "2612.1", "created": "2026-12-15", "category": "cs.RO", "title": "World models at home", "text": "A world model for a house."}])
    model = model or Model("g")
    checker = checker or cc.CrossChecker(Model("g"), Model("c"))
    collect = lambda row, today, ex: layer_1.gather(row, today, ex, lambda p, s: (3, []), lambda h, p: [
        {"kind": "filing", "title": "A", "text": "we build a world model", "url": "u"}])
    return layer_1.run(previous, recent=recent, weeks=history(end), meta={}, names={}, model=model, cache={}, checker=checker, now=now, update=update, collect=collect, **more)


class LayerTests(unittest.TestCase):
    def test_whole_run(self):
        out = run_layer()
        top = out["papers"]["keywords"]["month"]["rising"][0]
        self.assertEqual((top["name"], top["example"]["url"], len(top["weekly"])), ("World Model", "https://arxiv.org/abs/2612.1", 104))
        self.assertEqual((out["checked"]["world-model"]["tag"], out["checked"]["world-model"]["level"]), (cc.AGREED, "Emerging"))
        json.dumps(out)
        self.assertEqual([e["kind"] for e in activity.layer_1_events(None, out)], ["change", "check"])

    def test_same_week_is_not_judged_or_announced_again(self):
        first, checker = run_layer(), cc.CrossChecker(Model("g"), Model("c"))
        again = run_layer(first, checker=checker, now=NOW.replace(hour=15))
        self.assertEqual((checker.primary.calls, again["checked"]), (0, first["checked"]))
        self.assertEqual([e["kind"] for e in activity.layer_1_events(first, again)], ["check"])

    def test_source_down_keeps_the_last_data(self):
        def down(*a):
            raise SourceError("503")
        first = run_layer()
        out = run_layer(first, update=down, now=NOW.replace(hour=15))
        self.assertEqual((out["papers"], out["sources"]["papers"]["status"]), (first["papers"], "source_error"))
        self.assertEqual([e["kind"] for e in activity.layer_1_events(first, out)], ["error"])

    def test_models_down_keeps_the_counts_and_says_so(self):
        bad = Model("g", ModelError("503"))
        out = run_layer(model=bad, checker=cc.CrossChecker(bad, bad))
        self.assertIn("not cleaned", out["papers"]["note"])
        self.assertEqual(out["papers"]["keywords"]["month"]["rising"][0]["now"], 240)
        self.assertEqual(out["checked"]["world-model"]["tag"], cc.NO_RESULT)

    def test_a_name_may_not_say_more_than_was_counted(self):
        good = [("llm", "Large language model (LLM)"), ("on policy distillation", "On-policy distillation"), ("opd", "On-Policy Distillation"),
                ("ska mid", "Square Kilometre Array Mid (SKA-Mid)"), ("rv", "Radial velocities (RVs)"), ("world model", "World models"), ("gpt-6", "GPT-6")]
        bad = [("jev", "JevRerank"), ("weight space", "Weight-Space Foundation Model"), ("fusion technique", "LoRA Fusion Technique"),
               ("opsd", "Self-Distillation Initialization"), ("key and value", "Key-Value Cache")]
        self.assertEqual([p for p, n in good if not layer_1.fits(p, n)], [])
        self.assertEqual([p for p, n in bad if layer_1.fits(p, n)], [])

    def test_invented_name_is_replaced_by_what_the_paper_says(self):
        rows = {"rows": [{"phrase": "jev", "keep": True, "name": "JevRerank", "kind": "method", "plain": "A reranker."}]}
        names, failed = layer_1.clean_names([("jev", "JevRerank: a test", "We study JEV models.")], Say(rows), {})
        self.assertEqual((names["jev"]["name"], names["jev"]["plain"], failed), ("JEV", "", 0))

    def test_one_broken_reply_does_not_stop_the_naming(self):
        class Flaky(Model):
            def ask(self, *a, **k):
                r = super().ask(*a, **k)
                return Reply("{broken", "g") if self.calls == 1 else r
        model = Flaky("g")
        names, failed = layer_1.clean_names([(f"thing {i}", "", "") for i in range(40)], model, {})
        self.assertEqual((len(names), failed, model.calls), (40, 0, 3))

    def test_product_names_do_not_push_out_methods(self):
        rows = [{"phrase": f"m{i}", "now": 9, "before": 1} for i in range(30)] + [{"phrase": "tactile skin", "now": 9, "before": 1}]
        names = {f"m{i}": {"keep": True, "name": f"M{i}", "kind": "product", "plain": ""} for i in range(30)} | {"tactile skin": {"keep": True, "name": "Tactile skin", "kind": "device", "plain": ""}}
        self.assertEqual([r["phrase"] for r in layer_1.merge(rows, names, 10)][:2], ["tactile skin", "m0"])

    def test_two_spellings_are_one_keyword(self):
        rows = [{"phrase": "llm", "now": 90, "before": 1}, {"phrase": "large language model", "now": 70, "before": 1}, {"phrase": "better", "now": 9, "before": 1}]
        name = {"keep": True, "name": "LLM", "kind": "model", "plain": ""}
        out = layer_1.merge(rows, {"llm": name, "large language model": name, "better": name | {"keep": False, "name": "better"}}, 9)
        self.assertEqual([(r["now"], r["also"]) for r in out], [(90, ["large language model"])])


class Say:
    def __init__(self, *replies):
        self.replies = list(replies)

    def ask(self, instructions, content, max_output_tokens=0):
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return Reply(json.dumps(r), "m")


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.facts = report.facts(run_layer(), None)
        self.draft = {"headline": "World models rose", "summary": ["World models rose 200%.", "It is early."],
                      "sections": [{"title": "Robots", "paragraphs": ["World Model reached 240 papers. It grew 999% in Asia. Sales doubled."]}],
                      "doubts": ["One source only."], "watch": ["Check filings."]}

    def test_wrong_numbers_and_unsupported_sentences_are_removed(self):
        r = report.write(self.facts, Say(self.draft), Say({"unsupported": [{"n": 4, "why": "no sales data"}]}), NOW)
        self.assertEqual(r["sections"][0]["paragraphs"], ["World Model reached 240 papers."])
        self.assertEqual((r["id"], r["check"]["removed"]), ("2026-W51", 2))

    def test_second_model_down_is_said(self):
        self.assertFalse(report.write(self.facts, Say(self.draft), Say(ModelError("x")), NOW)["check"]["second_model"])

    def test_wrong_headline_stops_the_report(self):
        with self.assertRaises(ModelError):
            report.write(self.facts, Say(self.draft | {"headline": "Up 777%"}, self.draft | {"headline": "Up 778%"}), Say({"unsupported": []}), NOW)
        with self.assertRaises(ModelError):
            report.write(self.facts, Say(self.draft, self.draft), Say({"unsupported": [{"n": 0}]}, {"unsupported": [{"n": 0}]}), NOW)
        # One bad draft is not the end.
        r = report.write(self.facts, Say(self.draft | {"headline": "Up 777%"}, self.draft), Say({"unsupported": []}), NOW)
        self.assertEqual((r["headline"], r["check"]["drafts"]), ("World models rose", 2))

    def test_a_sentence_about_a_removed_one_goes_too(self):
        keep = lambda s: "999" not in s
        self.assertEqual(report._keep("A rose. B rose 999%. Treat that with caution. Its cause is open. C fell.", keep), "A rose. C fell.")
        self.assertEqual(report._keep("Exa sold 999 shares. A web search says it builds a search engine. C fell.", keep), "C fell.")
        self.assertEqual(report._keep("A rose. It is early.", keep), "A rose. It is early.")

    def test_the_age_of_a_source_may_be_written(self):
        draft = self.draft | {"summary": ["Patents show decisions from about 18 months ago."]}
        self.assertEqual(report.write(self.facts, Say(draft), Say({"unsupported": []}), NOW)["summary"], draft["summary"])

    def test_supervisor_reads_the_data_the_report_was_written_from(self):
        from signal_agent import supervisor as s
        path = Path(tempfile.mkdtemp()) / "r.pdf"
        path.write_bytes(b"%PDF" + b"x" * 6000)
        r = report.write(self.facts, Say(self.draft), Say({"unsupported": []}), NOW)
        def look(now_facts, saved, runs, latest=r):
            n = s.Notes()
            s.check_report(n, latest, now_facts, path, saved, runs)
            return [x["status"] for x in n.rows]
        early, late = [(NOW - timedelta(hours=5)).isoformat()], [(NOW + timedelta(hours=5)).isoformat()]
        self.assertEqual(look(self.facts, self.facts, early), [s.PASS] * 3)
        self.assertEqual(look({"new": 1}, self.facts, early), [s.PASS, s.PASS, s.FAIL])  # nothing ran since, so it must be the same
        self.assertEqual(look({"new": 1}, self.facts, late), [s.PASS, s.PASS])
        self.assertEqual(look(self.facts, self.facts, early, r | {"headline": "Up 777%"})[1], s.FAIL)
        self.assertEqual(look(self.facts, None, early), [s.PASS, s.UNKNOWN])

    def test_pdf(self):
        path = Path(tempfile.mkdtemp()) / "r.pdf"
        report.pdf(report.write(self.facts, Say(self.draft), Say({"unsupported": []}), NOW), path)
        self.assertTrue(path.read_bytes().startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
