import copy, unittest
from datetime import date, datetime, timedelta, timezone

import test_layer_1 as base
from signal_agent import supervisor as s
from signal_agent.budget import task_name
from signal_agent.crosscheck import load_prompt

NOW = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)


def run(start, minutes=10, result="success", state="completed"):
    return {"start": start, "end": start + timedelta(minutes=minutes), "result": result, "state": state, "url": ""}


def status(notes):
    return {r["check"]: r["status"] for r in notes.rows}


def feed(total, entries=""):
    return (f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:o="http://a9.com/-/spec/opensearch/1.1/"><o:totalResults>{total}</o:totalResults>{entries}</feed>').encode()


class RunTests(unittest.TestCase):
    def check(self, claim, record):
        n = s.Notes()
        late = s.check_runs(n, NOW, {a: record for a in s.AGENTS}, {"Layer 1": claim})
        return late, {r["check"]: r["status"] for r in n.rows if r["agent"] == "Layer 1"}

    def test_honest_run(self):
        late, r = self.check("2026-12-26T11:02:00+00:00", [run(NOW.replace(hour=11))])
        self.assertEqual((late, set(r.values())), ([], {s.PASS}))

    def test_a_lie_about_updating_is_caught(self):
        _, r = self.check("2026-12-26T11:02:00+00:00", [run(NOW - timedelta(hours=20))])
        self.assertEqual(r["The update time is real"], s.FAIL)

    def test_missed_run_is_restarted_once_a_day(self):
        started = []
        class Hub:
            def start(self, w): started.append(w)
        late, r = self.check("2026-12-20T11:02:00+00:00", [run(datetime(2026, 12, 20, 11, tzinfo=timezone.utc)), run(NOW - timedelta(hours=8), result="failure")])
        self.assertEqual((late, r["Ran on time"]), (["Layer 1"], s.FAIL))
        first = s.restart(late, Hub(), None, NOW)
        done = s.summary(s.Notes(), NOW, None, first)
        self.assertEqual((first, s.restart(late, Hub(), done, NOW + timedelta(hours=3)), started), (["Layer 1"], [], ["layer-1.yml"]))

    def test_forgotten_first_run_is_started(self):
        old = {a: [run(NOW - timedelta(hours=9))] for a in s.AGENTS}
        self.assertEqual(s.overdue(NOW, old, {}, {"Layer 1"}), ["Layer 1"])
        self.assertEqual(s.overdue(NOW, old, {}), [])
        tried = old | {"Layer 1": [run(NOW - timedelta(hours=2), result="failure")]}
        self.assertEqual(s.overdue(NOW, tried, {}, {"Layer 1"}), [])

    def test_running_agent_is_not_started_twice(self):
        late, _ = self.check("2026-12-20T11:02:00+00:00", [run(NOW, state="in_progress", result=None)])
        self.assertEqual(late, [])

    def test_invented_log_entry_is_caught(self):
        n, real = s.Notes(), {"at": "2026-12-26T11:02:00+00:00", "layer": 1, "title": "Real", "detail": ""}
        runs = {a: [run(NOW.replace(hour=11))] for a in s.AGENTS}
        s.check_log(n, [real], runs, NOW)
        s.check_log(n, [real, real | {"at": "2026-12-25T03:00:00+00:00", "title": "Invented"}], runs, NOW)
        self.assertEqual([r["status"] for r in n.rows], [s.PASS, s.FAIL])
        self.assertIn("Invented", n.rows[1]["detail"])


class LayerOneTests(unittest.TestCase):
    def setUp(self):
        self.data = base.run_layer()
        end = date(2026, 12, 14)
        self.recent = base.Recent()
        self.recent.add([{"id": f"2612.{i}", "created": "2026-12-15", "category": "cs.RO", "title": "T", "text": "Two world models."} for i in range(240)])
        self.box = {"recent": self.recent, "weeks": base.history(end), "meta": {"state": {"updated": "2026-12-26"}}}

    def look(self, data=None, total=1005, published="2026-12-15"):
        def get(url):
            if "id_list" not in url:
                return feed(total)
            ids = url.split("id_list=")[1].split("&")[0].split("%2C")
            return feed(1, "".join(f"<entry><id>http://arxiv.org/abs/{i}v2</id><published>{published}T00:00:00Z</published></entry>" for i in ids))
        n = s.Notes()
        s.check_layer_1(n, data or self.data, self.box, get)
        return status(n)

    def test_right_data_passes(self):
        self.assertEqual(set(self.look().values()), {s.PASS})

    def test_each_wrong_thing_is_caught(self):
        self.assertEqual(self.look(total=1500)["The paper count matches arXiv"], s.FAIL)
        self.assertEqual(self.look(published="2017-03-29")["Stored papers exist, with the right date"], s.FAIL)
        fake = copy.deepcopy(self.data)
        fake["papers"]["keywords"]["month"]["rising"][0]["now"] = 900
        self.assertEqual(self.look(fake)["Keyword counts are right"], s.FAIL)
        self.box["meta"]["state"]["updated"] = "2026-12-20"
        self.assertEqual(self.look()["The database agrees with the site"], s.FAIL)

    def test_cannot_look_is_not_a_pass(self):
        n = s.Notes()
        s.check_layer_1(n, self.data, self.box, lambda u: b"<html>busy")
        self.assertEqual(status(n)["The paper count matches arXiv"], s.UNKNOWN)

    def test_field_counts(self):
        saved = {}
        data = base.run_layer(fields=base.FieldTests().field_weeks(), save_fields=saved.update)
        recent = base.Recent()
        recent.add([{"id": str(i), "created": "2026-12-15", "category": "cs.RO" if i < 80 else "cs.CV", "title": "Tactile skins", "text": ""} for i in range(99)])
        def look(rows):
            n = s.Notes()
            s.check_fields(n, data, rows, recent)
            return n.rows[0]["status"]
        self.assertEqual(look(list(saved.values())), s.PASS)
        saved["cs.RO"]["keywords"]["month"]["rising"][0]["now"] = 300
        self.assertEqual(look(list(saved.values())), s.FAIL)
        self.assertEqual(look([]), s.FAIL)

    def verdicts(self, data, calls=None, auditor=None):
        task = task_name(load_prompt("analyst"))
        calls = [{"provider": p, "receipt": "id", "task": task} for p in ("gemini", "claude")] if calls is None else calls
        n = s.Notes()
        s.check_verdicts(n, data, calls, auditor)
        return status(n)

    def test_verdicts(self):
        self.assertEqual(set(self.verdicts(self.data).values()), {s.PASS})
        self.assertEqual(self.verdicts(self.data, [])["Both models were really called"], s.FAIL)
        lie = copy.deepcopy(self.data)
        r = next(iter(lie["checked"].values()))
        r["opinions"]["second"]["is_signal"] = False
        self.assertEqual(self.verdicts(lie)["Agreement tags are honest"], s.FAIL)
        r["opinions"]["primary"]["quote"] = "words that no paper ever contained"
        self.assertEqual(self.verdicts(lie)["Quotes are in the sources"], s.FAIL)

    def test_agreement_after_debate_cannot_pass_as_blind(self):
        lie = copy.deepcopy(self.data)
        next(iter(lie["checked"].values()))["blind"]["second"]["is_signal"] = False
        self.assertEqual(self.verdicts(lie)["Agreement tags are honest"], s.FAIL)

    def test_audit(self):
        self.assertEqual(self.verdicts(self.data, auditor=base.Say({"unsupported": [{"n": 0, "why": "x"}]}))["Reasons fit the evidence"], s.FAIL)
        self.assertEqual(self.verdicts(self.data, auditor=base.Say(base.ModelError("503")))["Reasons fit the evidence"], s.UNKNOWN)


class ClaudeTests(unittest.TestCase):
    def decide(self, reply, fail=False):
        n = s.Notes()
        n.test("Layer 3", "Ran on time", not fail, "x")
        return n, s.verdict(n, s.claims_for(base.run_layer(), None, None, [], None), reply)

    def test_claude_decides(self):
        n, d = self.decide(base.Say({"verdict": "trust", "summary": "All good.", "findings": [], "orders": []}))
        self.assertEqual((d["verdict"], d["by"], len(n.rows)), ("trust", "m", 1))

    def test_claude_cannot_talk_away_a_proven_failure(self):
        _, d = self.decide(base.Say({"verdict": "trust", "summary": "Fine.", "findings": [], "orders": []}), fail=True)
        self.assertEqual(d["verdict"], "careful")

    def test_a_serious_finding_fails_and_orders_are_limited(self):
        n, d = self.decide(base.Say({"verdict": "do_not_trust", "summary": "Bad.", "findings": [{"agent": "Layer 1", "problem": "Same data twice.", "serious": True}, {"agent": "Someone", "problem": "x"}],
                                     "orders": [{"agent": "Layer 1", "why": "stale"}, {"agent": "delete everything", "why": "x"}]}))
        self.assertEqual((n.rows[-1]["status"], len(d["findings"]), [o["agent"] for o in d["orders"]]), (s.FAIL, 1, ["Layer 1"]))

    def test_silent_claude_is_visible(self):
        for claude in (None, base.Say(base.ModelError("503")), base.Say({"verdict": "great"})):
            _, d = self.decide(claude)
            self.assertEqual((d["by"], d["verdict"]), (None, "careful"))


class LayerThreeTests(unittest.TestCase):
    def test_connecticut_bulk_filing_is_not_a_trend(self):
        data = {"connecticut": {"from": "2026-09-01", "to": "2026-12-01", "rising": [{"code": "513210", "name": "Software", "before": 5, "now": 60}]}}
        def look(one_address):
            now = [{"billingstreet": "1 Main St" if one_address else f"{i} Main St", "date_registration": f"2026-10-{i % 28 + 1:02d}"} for i in range(60)]
            notes = s.Notes()
            s.check_layer_3(notes, data, lambda u: base.json.dumps(now if "2026-09" in u else now[:5]).encode())
            return notes.rows[0]["status"]
        self.assertEqual((look(False), look(True)), (s.PASS, s.FAIL))

    def test_census(self):
        head = "sa,naics_sector,series,geo,year,jan,feb,mar,apr,may,jun,jul,aug,sep,oct,nov,dec\n"
        rows = "U,NAICS51,BA_BA,US,2026,10,20,0,0,0,0,0,0,0,0,0,0\nU,NAICS51,BA_BA,US,2025,0,0,0,0,0,0,0,0,0,0,0,30\n"
        def look(n):
            notes = s.Notes()
            s.check_layer_3(notes, {"census": {"latest_month": "2026-02", "sectors": [{"code": "NAICS51", "name": "Information", "applications_3m": n}]}},
                            lambda u: (head + rows).encode(), lambda r, k: r)
            return notes.rows[0]["status"]
        self.assertEqual((look(60), look(90)), (s.PASS, s.FAIL))


class RecountTests(unittest.TestCase):
    def test_names_in_italics_are_found(self):
        for text in ("the Gaia DR4 epoch data", r"the {\it Gaia} DR4 epoch data", r"\textit{Gaia} DR4 epochs", "Gaia~DR4 epoch", "*Gaia* DR4 epoch"):
            self.assertEqual(s.recount("gaia dr4 epoch", [{"title": "", "text": text}]), 1, text)
        self.assertEqual(s.recount("gaia dr4 epoch", [{"title": "", "text": "Gaia and the DR4 epoch"}]), 0)


class ReasonsKeyTests(unittest.TestCase):
    def test_a_changed_reason_is_read_again(self):
        row = lambda reason: {"a": {"final": {"reason": reason}, "evidence": [{"text": "x"}]}, "b": {"final": None, "evidence": []}}
        self.assertEqual(s.reasons_key(row("Grew.")), s.reasons_key(row("Grew.")))
        self.assertNotEqual(s.reasons_key(row("Grew.")), s.reasons_key(row("")))


if __name__ == "__main__":
    unittest.main()
