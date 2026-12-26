import json, tempfile, unittest
from pathlib import Path

from signal_agent import crosscheck as cc
from signal_agent.budget import Budget, BudgetExceeded, FileLedger
from signal_agent.models import Claude, ModelError, Rejected, Reply
from signal_agent.pricing import HAIKU, SONNET, cost_usd, worst_case_usd


def budget(cap=20.0, month="2026-12"):
    return Budget(FileLedger(Path(tempfile.mkdtemp()) / "b.json"), cap, lambda: month)


def claude_post(tokens_in=1000, tokens_out=500, calls=None):
    def post(url, headers, body, timeout=0):
        if calls is not None:
            calls.append(body)
        return {"content": [{"type": "text", "text": "ok"}],
                "usage": {"input_tokens": tokens_in, "output_tokens": tokens_out}}
    return post


class Fake:
    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def ask(self, prompt, max_output_tokens=4096):
        self.prompts.append(prompt)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return Reply(json.dumps({"verdicts": r}), "fake")


QUOTE = "optical interconnect supply is constrained"
CAND = cc.Candidate("t1", "Optical interconnect", [
    {"kind": "filing", "text": f"We note that {QUOTE} through 2027.", "url": "u1"},
    {"kind": "paper", "text": "A photonic interconnect at low power.", "url": "u2"},
    {"kind": "community", "text": "Show HN: photonic link simulator", "url": "u3"}])


def v(signal=True, stage="early", quote=QUOTE, id="t1"):
    return [{"id": id, "is_signal": signal, "stage": stage, "quote": quote, "reason": "r"}]


class BudgetTests(unittest.TestCase):
    def test_prices(self):
        self.assertAlmostEqual(cost_usd(SONNET, 1_000_000, 100_000), 3.0)
        self.assertAlmostEqual(cost_usd(HAIKU, 100_000, 0), 0.01)
        self.assertAlmostEqual(cost_usd(HAIKU, 200_000, 0), 0.10)
        with self.assertRaises(ValueError):
            cost_usd("unknown-model", 1, 1)

    def test_never_passes_cap(self):
        b, calls = budget(cap=0.5), []
        c = Claude("k", SONNET, b, claude_post(2000, 4096, calls))
        stopped = False
        for _ in range(200):
            try:
                c.ask("x" * 2000)
            except BudgetExceeded:
                stopped = True
                break
            self.assertLessEqual(b.spent(), 0.5)
        self.assertTrue(stopped)
        self.assertLessEqual(b.spent(), 0.5)
        n = len(calls)
        with self.assertRaises(BudgetExceeded):
            c.ask("x" * 2000)
        self.assertEqual(len(calls), n, "a blocked call must not reach the API")

    def test_settles_to_real_cost(self):
        b = budget()
        Claude("k", SONNET, b, claude_post(1000, 500)).ask("hello")
        self.assertAlmostEqual(b.spent(), cost_usd(SONNET, 1000, 500))

    def test_rejection_refunds_but_timeout_does_not(self):
        def fail(err):
            def post(*a, **k): raise err
            return post
        b = budget()
        with self.assertRaises(Rejected):
            Claude("k", SONNET, b, fail(Rejected("400"))).ask("hi")
        self.assertAlmostEqual(b.spent(), 0)
        with self.assertRaises(ModelError):
            Claude("k", SONNET, b, fail(ModelError("timeout"))).ask("hi")
        self.assertAlmostEqual(b.spent(), worst_case_usd(SONNET, "hi", 4096))

    def test_new_month_resets(self):
        month = ["2026-12"]
        b = Budget(FileLedger(Path(tempfile.mkdtemp()) / "b.json"), 1.0, lambda: month[0])
        b.reserve(1.0)
        with self.assertRaises(BudgetExceeded):
            b.reserve(0.01)
        month[0] = "2027-01"
        b.reserve(0.5)
        self.assertAlmostEqual(b.spent(), 0.5)


class CrossCheckTests(unittest.TestCase):
    def one(self, *args):
        return cc.CrossChecker(*args).run([CAND])[0]

    def test_agree(self):
        r = self.one(Fake(v()), Fake(v()))
        self.assertEqual(r.tag, cc.AGREED)
        self.assertEqual(cc.signal_level(r, CAND), "Confirmed")

    def test_first_round_is_blind(self):
        a, b = Fake(v()), Fake(v())
        self.one(a, b)
        self.assertNotIn("other_answer", a.prompts[0] + b.prompts[0])

    def test_agree_after_debate(self):
        r = self.one(Fake(v(), v()), Fake(v(False), v()))
        self.assertEqual(r.tag, cc.AGREED_AFTER_DEBATE)

    def test_disputed_keeps_all_opinions_and_no_final(self):
        r = self.one(Fake(v(), v()), Fake(v(False), v(False)), Fake(v()))
        self.assertEqual(r.tag, cc.DISPUTED)
        self.assertIsNone(r.final)
        self.assertEqual(set(r.opinions), {"primary", "second", "judge"})
        self.assertEqual(cc.signal_level(r, CAND), "Unconfirmed")

    def test_invented_quote_cannot_agree(self):
        fake = "supply is completely sold out forever"
        r = self.one(Fake(v(quote=fake), v(quote=fake)), Fake(v(quote=fake), v(quote=fake)))
        self.assertEqual(r.tag, cc.DISPUTED)

    def test_budget_reached_uses_gemini_only(self):
        b = budget(cap=0.0)
        r = self.one(Fake(v()), Claude("k", HAIKU, b, claude_post()))
        self.assertEqual(r.tag, cc.NOT_CROSS_CHECKED)
        self.assertEqual(r.note, "Monthly budget reached")
        self.assertNotEqual(cc.signal_level(r, CAND), "Confirmed")

    def test_budget_reached_mid_debate(self):
        r = self.one(Fake(v(), v()), Fake(v(False), BudgetExceeded("x")))
        self.assertEqual(r.tag, cc.DISPUTED)
        self.assertIn("budget", r.note)

    def test_second_model_down(self):
        self.assertEqual(self.one(Fake(v()), Fake(ModelError("503"))).tag, cc.NOT_CROSS_CHECKED)

    def test_bad_rows_are_dropped(self):
        r = self.one(Fake(v(stage="huge")), Fake(v()))
        self.assertEqual(r.tag, cc.NO_RESULT)


if __name__ == "__main__":
    unittest.main()
