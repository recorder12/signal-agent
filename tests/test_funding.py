import io, json, unittest, zipfile
from datetime import date, datetime, timedelta, timezone

import test_layer_1 as base
from signal_agent import activity, funding as f, layer_1, supervisor as s, trends
from signal_agent.budget import Budget, FileLedger
from signal_agent.models import Claude, ModelError, Rejected, Reply
from signal_agent.pricing import HAIKU
from signal_agent.web import SourceError

TODAY, NOW = date(2026, 12, 26), datetime(2026, 12, 26, 13, tzinfo=timezone.utc)
quiet = lambda s: None
FORM = """<XML><edgarSubmission><submissionType>D</submissionType><primaryIssuer><cik>0000000077</cik><entityName>Light &amp; Chip Inc</entityName>
<issuerAddress><city>AUSTIN</city><stateOrCountry>TX</stateOrCountry></issuerAddress><yearOfInc><withinFiveYears>true</withinFiveYears><value>2025</value></yearOfInc></primaryIssuer>
<offeringData><industryGroup><industryGroupType>Other Technology</industryGroupType></industryGroup><businessCombinationTransaction><isBusinessCombinationTransaction>false</isBusinessCombinationTransaction></businessCombinationTransaction>
<offeringSalesAmounts><totalOfferingAmount>Indefinite</totalOfferingAmount><totalAmountSold>90000000</totalAmountSold></offeringSalesAmounts></offeringData></edgarSubmission></XML>"""


def zipped(rows):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("q/FORMDSUBMISSION.tsv", "ACCESSIONNUMBER\tFILING_DATE\tSUBMISSIONTYPE\tTESTORLIVE\n" + "".join(f"{i}\t{d}\t{t}\tLIVE\n" for i, d, t, _ in rows))
        z.writestr("q/ISSUERS.tsv", "ACCESSIONNUMBER\tIS_PRIMARYISSUER_FLAG\tCIK\tENTITYNAME\tCITY\tSTATEORCOUNTRY\tYEAROFINC_VALUE_ENTERED\n" + "".join(f"{i}\tYES\t0009\tAcme {i}\tX\tNY\t\n" for i, *_ in rows))
        z.writestr("q/OFFERING.tsv", "ACCESSIONNUMBER\tINDUSTRYGROUPTYPE\tTOTALAMOUNTSOLD\tTOTALOFFERINGAMOUNT\tISBUSINESSCOMBINATIONTRANS\n" + "".join(f"{i}\tOther Technology\t{a}\tIndefinite\tfalse\n" for i, _, _, a in rows))
    return raw.getvalue()


def get(url):
    if "_d.zip" in url:
        name = url.rsplit("/", 1)[1][:6]
        if name < "2026q2":
            return zipped([(f"{name}-1", "15-" + {"1": "FEB", "2": "MAY", "3": "AUG", "4": "NOV"}[name[5]] + f"-{name[:4]}", "D", 1000)])
        if name == "2026q2":
            return zipped([("a", "15-MAY-2026", "D", 1000), ("b", "15-MAY-2026", "D/A", 5)])
        raise SourceError("www.sec.gov: HTTP 404 no")
    if url.endswith("index.json"):
        return json.dumps({"directory": {"item": [{"name": "master.20260803.idx"}] if "QTR3" in url else [{"name": "master.20261222.idx"}, {"name": "master.20261223.idx"}] if "QTR4" in url else []}}).encode()
    day = url.split("master.")[1][:8]
    return f"77|LIGHT|D|{day}|edgar/data/77/x-{day}.txt\n78|OLD|D/A|{day}|edgar/data/78/y.txt\n".encode()


def raise_(i, sold, founded=0, industry="Other Technology", name="Plain Inc", day="2026-12-15"):
    return {"id": str(i), "date": day, "name": name, "cik": "5", "city": "X", "state": "NY", "industry": industry, "founded": founded, "sold": sold, "offered": 0, "merger": False}


def history(industry="Other Technology", n=20, amount=500_000):
    end = trends.monday(TODAY)
    return {k: [raise_(f"{k}-{i}", amount + i, industry=industry, day=k) for i in range(n)] for k in trends.weeks_back(end, 0, 110)}


class CollectTests(unittest.TestCase):
    def test_quarters_then_days_and_no_double_count(self):
        weeks, meta = {}, {}
        out = f.collect(TODAY, weeks, meta, get, lambda u, n: FORM.encode(), quiet)
        self.assertEqual((out["left"], meta["state"]["quarters"][-1], meta["state"]["days"]), (0, "2026q2", ["2026-08-03", "2026-12-22", "2026-12-23"]))
        self.assertEqual([r["id"] for r in weeks["2026-05-11"]], ["a"])
        self.assertEqual(weeks["2026-12-21"][0] | {"id": ""}, raise_("", 90_000_000, 2025, name="Light & Chip Inc", day="2026-12-22") | {"cik": "77", "city": "Austin", "state": "TX"})
        self.assertEqual(f.collect(TODAY, weeks, meta, get, lambda u, n: FORM.encode(), quiet)["new"], 0)

    def test_time_limit_saves_and_continues(self):
        weeks, meta, ticks = {}, {}, iter([0, 0, 1e9])
        out = f.collect(TODAY, weeks, meta, get, lambda u, n: FORM.encode(), quiet, lambda: next(ticks))
        self.assertEqual((out["left"], out["next"]), (2, "2026-12-22"))
        self.assertEqual(f.collect(TODAY, weeks, meta, get, lambda u, n: FORM.encode(), quiet)["left"], 0)

    def test_unreadable_day_is_an_error_not_a_quiet_day(self):
        def many(url):
            return b"".join(f"1|A|D|20261222|edgar/data/1/{i}.txt\n".encode() for i in range(9)) if "master." in url else get(url)
        with self.assertRaises(SourceError):
            f.read_day(date(2026, 12, 22), many, lambda u, n: b"<html>busy", quiet)


class UnusualTests(unittest.TestCase):
    def find(self, *rows, **k):
        w = history(**k)
        w["2026-12-14"] += rows
        return {r["id"]: r["why"] for r in f.unusual(w, TODAY)}

    def test_large_young_rare(self):
        self.assertEqual(self.find(raise_("big", 90_000_000), raise_("small", 900_000)), {"big": ["large", "rare"]})
        self.assertEqual(self.find(raise_("new", 12_000_000, 2025), amount=2_000_000, n=20), {"new": ["young", "rare"]})
        w = history(amount=15_000_000)
        w["2026-12-14"].append(raise_("usual", 15_000_010))
        self.assertEqual(f.unusual(w, TODAY), [])

    def test_funds_and_vehicles_are_left_out(self):
        self.assertEqual(self.find(raise_("a", 90_000_000, industry=f.FUNDS), raise_("b", 90_000_000, name="Rocket SPV LLC"), raise_("c", 90_000_000, name="Harbor Growth L.P."),
                                   raise_("d", 90_000_000) | {"merger": True}), {})

    def test_statistics(self):
        rows = {r["name"]: r for r in f.statistics(history(), date(2026, 12, 14))}
        self.assertEqual(rows["All companies"]["periods"]["month"]["count"], {"now": 80, "before": 80.0, "change": 0.0, "year_ago": 80, "yoy": 0.0})


class Finder:
    def __init__(self, answer): self.answer, self.calls = answer, 0
    def search(self, prompt, content):
        self.calls += 1
        if isinstance(self.answer, Exception): raise self.answer
        return Reply("I found it. " + json.dumps(self.answer), "m"), {"https://news.example/a": "Light raises"}


GOOD = {"found": True, "does": "Makes optical chips.", "technology": "Silicon photonics", "investors": "", "why_same": "Austin, same amount", "sources": ["https://news.example/a", "https://made.up/b"]}


class LookupTests(unittest.TestCase):
    def test_only_links_that_the_search_returned(self):
        notes, model = {}, Finder(GOOD)
        f.look_up([raise_(1, 5)], notes, model)
        f.look_up([raise_(1, 5)], notes, model)
        self.assertEqual((notes["1"]["sources"], model.calls), ([{"title": "Light raises", "url": "https://news.example/a"}], 1))
        f.look_up([raise_(2, 5)], notes, Finder(GOOD | {"sources": ["https://made.up/b"]}))
        self.assertEqual(notes["2"], {"found": False})

    def test_failure_is_tried_again(self):
        notes = {}
        self.assertEqual((f.look_up([raise_(1, 5)], notes, Finder(ModelError("503")))["failed"], notes), (1, {"1 tries": 1}))
        for _ in range(3):
            last = f.look_up([raise_(1, 5)], notes, Finder(ModelError("503")))
        self.assertEqual((last["failed"], notes), (0, {"1 tries": 3}))

    def test_a_rate_limit_is_waited_out(self):
        waits, notes, model = [], {}, Finder(GOOD)
        real, model.search = model.search, lambda *a: real(*a) if waits else (_ for _ in ()).throw(Rejected("HTTP 429: slow down"))
        self.assertEqual((f.look_up([raise_(1, 5)], notes, model, sleep=waits.append)["searched"], waits), (1, [65]))

    def test_search_cost_is_in_the_budget(self):
        import tempfile, pathlib
        ledger = FileLedger(pathlib.Path(tempfile.mkdtemp()) / "b.json")
        budget = Budget(ledger, 20, lambda: "2026-12", "claude")
        data = {"id": "x", "usage": {"input_tokens": 1_000, "output_tokens": 0, "server_tool_use": {"web_search_requests": 2}},
                "content": [{"type": "web_search_tool_result", "content": [{"url": "https://a", "title": "A"}]}, {"type": "text", "text": "{}"}]}
        reply, found = Claude("k", HAIKU, budget, post=lambda *a, **k: data).search("i", "c")
        self.assertEqual(found, {"https://a": "A"})
        self.assertAlmostEqual(budget.spent(), 0.0201)
        self.assertAlmostEqual(reply.cost_usd, 0.0201)

    def test_a_cut_off_answer_is_asked_again_with_more_room(self):
        import tempfile, pathlib
        budget, limits = Budget(FileLedger(pathlib.Path(tempfile.mkdtemp()) / "b.json"), 20, lambda: "2026-12", "claude"), []

        def post(url, headers, body, **k):
            limits.append((body["max_tokens"], body.get("output_config")))
            done = len(limits) > 1
            return {"id": "x", "usage": {"input_tokens": 10, "output_tokens": 10}, "stop_reason": "end_turn" if done else "max_tokens", "content": [{"type": "thinking", "thinking": ""}] + ([{"type": "text", "text": "{}"}] if done else [])}
        self.assertEqual((Claude("k", HAIKU, budget, post=post).ask("i", "c", 1000).text, limits), ("{}", [(1000, None), (2000, {"effort": "low"})]))

    def test_a_search_without_an_answer_is_asked_once_more(self):
        import tempfile, pathlib
        sent = []
        def post(url, headers, body, **k):
            sent.append(body)
            return {"id": "x", "usage": {"input_tokens": 1_000, "output_tokens": 0}, "stop_reason": "end_turn",
                    "content": [{"type": "web_search_tool_result", "content": [{"url": "https://a", "title": "A"}]}] if len(sent) == 1 else [{"type": "text", "text": "{}" if len(sent) == 2 else "?"}]}
        model = Claude("k", HAIKU, Budget(FileLedger(pathlib.Path(tempfile.mkdtemp()) / "b.json"), 20, lambda: "2026-12", "claude"), post=post)
        self.assertEqual((model.search("i", "c")[1], len(sent), sent[1]["tool_choice"], len(sent[1]["messages"])), ({"https://a": "A"}, 2, {"type": "none"}, 3))
        with self.assertRaises(ModelError):
            model.search("i", "c")


class RunTests(unittest.TestCase):
    def go(self, previous=None, broken=False, **k):
        weeks = history()
        weeks["2026-12-21"].append(raise_("star", 90_000_000, 2025, name="Light & Chip Inc", day="2026-12-22"))
        meta = {"state": {"quarters": ["x"], "days": ["2026-12-22", "2026-12-23"], "daily_from": "2026-12-20"}}
        def down(u): raise SourceError("503")
        return f.run(previous, weeks, meta, {}, Finder(GOOD), NOW, get=down if broken else get, read=lambda u, n: FORM.encode(), sleep=quiet), weeks

    def test_run_events_and_failure(self):
        out, _ = self.go()
        h = out["highlights"][0]
        self.assertEqual((out["through"], h["name"], h["why"], h["note"]["does"]), ("2026-12-20", "Light & Chip Inc", ["large", "young", "rare"], "Makes optical chips."))
        json.dumps(out)
        self.assertEqual([e["kind"] for e in activity.funding_events(None, out)], ["change", "check"])
        bad, _ = self.go(out, broken=True)
        self.assertEqual((bad["highlights"], [e["kind"] for e in activity.funding_events(out, bad)]), (out["highlights"], ["error"]))

    def test_supervisor(self):
        out, weeks = self.go()
        index = lambda u: json.dumps({"directory": {"item": [{"name": "master.20261215.idx"}]}}).encode() if u.endswith("json") else ("D           X  1  20261215  edgar/data/1/z.txt\n" * 1).encode()
        weeks["2026-12-14"] = [raise_("z", 5, day="2026-12-15")]
        def look(d, w=weeks):
            n = s.Notes()
            s.check_funding(n, d, w, index, lambda u, k: FORM.encode())
            return [r["status"] for r in n.rows]
        self.assertEqual(look(out), [s.PASS, s.PASS])
        self.assertEqual(look(out | {"highlights": [out["highlights"][0] | {"sold": 5}]})[1], s.FAIL)
        weeks["2026-12-14"] = [raise_(str(i), 5, day="2026-12-15") for i in range(9)]
        self.assertEqual(look(out)[0], s.FAIL)


class Turns(base.Say):
    """Answers in turn, and must not be asked more often."""


class ReasonTests(unittest.TestCase):
    BAD, FINE = {"unsupported": [{"n": 0, "why": "x"}]}, {"unsupported": []}

    def go(self, previous=None, auditor=(), writer=()):
        out = base.run_layer(previous, auditor=Turns(*auditor), writer=Turns(*writer))
        return out, out["checked"]["world-model"]

    def test_a_good_reason_stays(self):
        self.assertEqual(self.go(auditor=[self.FINE])[1]["final"]["reason"], "Grew.")

    def test_a_refused_reason_is_written_again_and_read_again(self):
        out, r = self.go(auditor=[self.BAD, self.FINE], writer=[{"rows": [{"n": 0, "reason": "More groups use it."}, {"n": 7, "reason": "other"}]}])
        self.assertEqual((r["final"]["reason"], r["tag"]), ("More groups use it.", "Agreed"))
        self.assertIn("1 were written again, and 0 verdicts were withdrawn", out["audit"])

    def test_no_reason_means_no_verdict(self):
        for auditor, writer in (([self.BAD, self.BAD], [{"rows": [{"n": 0, "reason": "Still too much."}]}]), ([self.BAD], [{"rows": [{"n": 0, "reason": ""}]}])):
            r = self.go(auditor=auditor, writer=writer)[1]
            self.assertEqual((r["final"], r["tag"], r["level"]), (None, "No supported reason", "Unconfirmed"))
            n = s.Notes()
            s.check_verdicts(n, {"checked": {"world-model": r}}, None)
            self.assertEqual(n.rows[0]["status"], s.PASS)

    def test_stored_and_empty_reasons_are_read_once(self):
        first = base.run_layer()  # judged before this check existed
        first["checked"]["world-model"]["final"] |= {"reason": ""}
        second, r = self.go(first, [self.FINE, self.FINE], [{"rows": [{"n": 0, "reason": "More groups use it."}]}])
        self.assertEqual(r["final"]["reason"], "More groups use it.")
        self.assertEqual(self.go(second)[0]["audit"], second["audit"])

    def test_a_failed_audit_is_tried_again(self):
        out, r = self.go(auditor=[ModelError("503")])
        self.assertEqual((out["audit"], out["audited_with"], r["final"]["reason"]), ("The reasons were not checked.", None, "Grew."))


if __name__ == "__main__":
    unittest.main()
