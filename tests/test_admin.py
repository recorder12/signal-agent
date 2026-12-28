import json, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from signal_agent import admin, supervisor as s, tasks
from signal_agent.budget import Budget, BudgetExceeded, FileLedger, task_name
from signal_agent.crosscheck import load_prompt
from signal_agent.models import Reply
from signal_agent.pricing import GEMINI_LITE, HAIKU, OPUS, SONNET
from signal_agent.store import pack

NOW = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)
OLD = load_prompt("shortage_join")
NEW = OLD.rstrip() + "\n- One more rule.\n"


class Fake:
    def __init__(self, model, answer='{"rows": [{"name": "A", "facts": [1]}]}'):
        self.model, self.answer, self.asked = model, answer, []
        self.budget = Budget(FileLedger(Path(tempfile.mkdtemp()) / "b.json"), provider="gemini" if "gemini" in model else "claude")

    def ask(self, instructions, content, limit=4096):
        self.asked.append((instructions, content, limit))
        if isinstance(self.answer, Exception):
            raise self.answer
        return Reply(self.answer, self.model, 10, 10, 0.001)

    def search(self, instructions, content, searches=3, limit=2048):
        return self.ask(instructions, content, limit), {"https://a.com": "A"}


class Collection(dict):
    """The one operation of the database that the examples use."""
    def update_one(self, where, change, upsert=False):
        push = change["$push"]["rows"]
        self[where["_id"]] = (self.get(where["_id"], []) + push["$each"])[push["$slice"]:]

    def find_one(self, where):
        return {"rows": self[where["_id"]]} if where["_id"] in self else None


class Tasks(unittest.TestCase):
    def test_every_prompt_is_a_task(self):
        self.assertEqual(set(tasks.TASKS), {p.stem for p in tasks.PROMPTS.glob("*.md")})
        self.assertEqual(len({task_name(load_prompt(t)) for t in tasks.TASKS}), len(tasks.TASKS))
        for t in tasks.TASKS.values():
            self.assertTrue(t.get("claude") or t.get("gemini") or t.get("fixed"), t["id"])

    def test_the_chosen_model_is_asked_for_its_task_only(self):
        base, made, box = Fake(SONNET), {}, tasks.Examples(Collection())
        make = lambda m: made.setdefault(m, Fake(m))
        p = tasks.Picked(base, make, {"shortage_join": {"claude": {"model": HAIKU, "since": ""}}, "filings": {"gemini": {"model": GEMINI_LITE, "since": ""}}}, box)
        self.assertEqual(p.ask(OLD, "q", 12000).model, HAIKU)
        self.assertEqual(p.ask(load_prompt("filings"), "q").model, SONNET)  # that choice is for Gemini
        self.assertEqual(p.ask("another text", "q").model, SONNET)
        self.assertEqual(p.search(load_prompt("maker"), "q", 2, 1000)[1], {"https://a.com": "A"})
        kept = box.get("shortage_join", "claude")
        self.assertEqual([(e["content"], e["more"], e["model"], e["kind"]) for e in kept], [("q", [12000], HAIKU, "ask")])
        self.assertEqual(box.get("maker", "claude")[0]["more"], [2, 1000])

    def test_words_of_members_are_never_kept_and_only_two_examples_stay(self):
        box = tasks.Examples(Collection())
        p = tasks.Picked(Fake(GEMINI_LITE), Fake, {}, box)
        for t in ("community_words", "topics"):
            p.ask(load_prompt(t), "a title by a member")
        self.assertEqual(box.c, {})
        for n in range(4):
            p.ask(load_prompt("keywords"), str(n))
        self.assertEqual([e["content"] for e in box.get("keywords", "gemini")], ["2", "3"])

    def test_costs_come_from_receipts(self):
        row = lambda task, usd, days=1, **k: {"at": (NOW - timedelta(days=days)).isoformat(timespec="seconds"), "provider": "claude", "model": HAIKU, "task": task_name(load_prompt(task)), "cost_usd": usd} | k
        out = tasks.costs([row("report", 0.5, tokens=[50_000, 1000], searches=0), row("report", 0.5), row("report", 9, days=40), row("report", 9, purpose="test"),
                           row("company", 0.02), row("company", 0.02, tokens=[1000, 100], searches=2), {"at": NOW.isoformat(), "provider": "claude", "model": HAIKU, "task": "gone", "cost_usd": 1}], NOW)
        r = out["report"]["claude"]
        self.assertEqual((r["calls"], r["usd"]), (2, 1.0))
        self.assertAlmostEqual(r["with"][SONNET], 0.5 * 20 + 0.11, 3)
        c = out["company"]["claude"]
        self.assertAlmostEqual(c["with"][HAIKU], 2 * (0.0001 + 0.00005 + 0.02), 3)
        self.assertNotIn("gone", out)


class Admin(unittest.TestCase):
    def setUp(self):
        self.box = tasks.Examples(Collection())
        self.keep = lambda **k: self.box.add("shortage_join", "claude", {"kind": "ask", "content": "facts", "more": [100], "answer": '{"rows": [{"name": "A", "facts": [1]}]}', "model": SONNET, "prompt": tasks.digest(OLD), "at": "x"} | k)

    def run_test(self, model, text=NEW, name="shortage_join"):
        return admin.test(name, text, self.box, lambda provider, wanted, then: model)

    def test_same_question_before_and_after(self):
        self.keep()
        m = Fake(SONNET)
        out = self.run_test(m)
        self.assertTrue(out["ok"])
        self.assertEqual([a[0] for a in m.asked], [NEW])  # the kept answer is used for the old prompt
        self.assertEqual((out["cost"], out["rows"][0]["question"]), (0.001, "facts"))
        m2 = Fake(HAIKU)
        self.run_test(m2)
        self.assertEqual([a[0] for a in m2.asked], [OLD, NEW])

    def test_an_answer_that_the_code_cannot_read_stops_it(self):
        self.keep()
        for answer, word in (("Sure! Here you go", "JSON"), ('{"list": []}', "rows"), ('{"rows": [{"name": "A"}]}', "facts"), (BudgetExceeded("x"), "budget")):
            out = self.run_test(Fake(SONNET, answer))
            self.assertFalse(out["ok"])
            self.assertIn(word, out["rows"][0]["problem"])

    def test_no_example_is_not_a_pass(self):
        out = self.run_test(Fake(SONNET))
        self.assertFalse(out["ok"])

    def test_made_up_questions_for_words_of_members(self):
        text = load_prompt("community_words").rstrip() + "\n- One more rule.\n"
        out = self.run_test(Fake(GEMINI_LITE), text, "community_words")
        self.assertTrue(out["ok"] and out["rows"][0]["made_up"])

    def test_bad_texts_are_refused(self):
        for text in (OLD, "short", "Another first line\n" + NEW, NEW + "sk-ant-abc", NEW + "x" * 20_000):
            with self.assertRaises(ValueError):
                admin.check_text("shortage_join", text)
        for name in ("../CLAUDE", "models", ""):
            with self.assertRaises(ValueError):
                admin.check_text(name, NEW)

    def test_only_a_tested_text_goes_live(self):
        folder = Path(tempfile.mkdtemp())
        admin.PROMPTS, before = folder, admin.PROMPTS
        self.addCleanup(lambda: setattr(admin, "PROMPTS", before))
        key = f"shortage_join:{tasks.digest(NEW)}"
        for tested in ({}, {key: {"ok": False}}, {f"filings:{tasks.digest(NEW)}": {"ok": True}}):
            with self.assertRaises(ValueError):
                admin.apply("shortage_join", NEW, tested)
        self.assertEqual(list(folder.iterdir()), [])
        admin.apply("shortage_join", NEW.replace("\n", "\r\n"), {key: {"ok": True}})
        self.assertEqual((folder / "shortage_join.md").read_text(), NEW)

    def test_models(self):
        file = Path(tempfile.mkdtemp()) / "models.json"
        file.write_text("{}")
        before = admin.CHOICES
        admin.CHOICES = tasks.CHOICES = file
        self.addCleanup(lambda: (setattr(admin, "CHOICES", before), setattr(tasks, "CHOICES", before)))
        admin.set_model("report", "claude", OPUS, NOW)
        self.assertEqual(tasks.choices()["report"]["claude"]["model"], OPUS)
        for bad in (("report", "claude", OPUS), ("report", "claude", "gpt-9"), ("report", "gemini", GEMINI_LITE), ("analyst", "claude", OPUS), ("nothing", "claude", OPUS), ("filings", "claude", "auto")):
            with self.assertRaises(ValueError):
                admin.set_model(*bad, NOW)
        admin.set_model("report", "claude", "auto", NOW)
        self.assertEqual(json.loads(file.read_text()), {})

    def test_going_back_only_to_a_live_version(self):
        a, b = "a" * 40, "b" * 40
        folder = Path(tempfile.mkdtemp())
        (folder / "prompts").mkdir()
        (folder / "prompts" / "report.md").write_text("now")
        before, admin.ROOT = admin.ROOT, folder
        self.addCleanup(lambda: setattr(admin, "ROOT", before))
        git = lambda *x: f"{a}\n" if x[0] == "log" else "2026-12-20\n" if "-s" in x else "then"
        for name, sha in (("report", b), ("report", "main"), ("report", f"{a} --all"), ("../x", a)):
            with self.assertRaises(ValueError):
                admin.restore(name, sha, git)
        self.assertIn("2026-12-20", admin.restore("report", a, git))
        self.assertEqual((folder / "prompts" / "report.md").read_text(), "then")

    def test_the_supervisor_compares_choices_with_receipts(self):
        def check(raw, calls):
            n = s.Notes()
            s.check_choices(n, raw, calls)
            return [r["status"] for r in n.rows]
        raw = json.dumps({"report": {"claude": {"model": SONNET, "since": "2026-12-27T00:00:00+00:00"}}})
        call = lambda model, **k: {"at": "2026-12-28T00:00:00+00:00", "provider": "claude", "model": model, "task": task_name(load_prompt("report"))} | k
        self.assertEqual(check("{}", []), [])
        self.assertEqual(check(raw, [call(SONNET), call(HAIKU, purpose="test"), call(HAIKU, at="2026-12-26T00:00:00+00:00")]), [s.PASS])
        self.assertEqual(check(raw, [call(HAIKU)]), [s.FAIL])
        self.assertEqual(check(raw, None), [s.UNKNOWN])
        self.assertEqual(check(raw.replace("sonnet", "other"), []), [s.FAIL])
        self.assertEqual(check("[", []), [s.FAIL])


if __name__ == "__main__":
    unittest.main()
