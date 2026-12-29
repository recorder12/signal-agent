import json, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path

from signal_agent import crosscheck as cc
from signal_agent.budget import Budget, BudgetExceeded, FileLedger, choose_mode
from signal_agent.models import Claude, Gemini, ModelError, Rejected, Reply
from signal_agent.pricing import GEMINI_LITE, HAIKU, SONNET, cost_usd, worst_case_usd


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
    model = "fake"

    def __init__(self, *replies):
        self.model = f"fake-{id(self)}"
        self.replies, self.prompts = list(replies), []

    def ask(self, instructions, content, max_output_tokens=4096):
        self.prompts.append(instructions + content)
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
                c.ask("", "x" * 2000)
            except BudgetExceeded:
                stopped = True
                break
            self.assertLessEqual(b.spent(), 0.5)
        self.assertTrue(stopped)
        self.assertLessEqual(b.spent(), 0.5)
        n = len(calls)
        with self.assertRaises(BudgetExceeded):
            c.ask("", "x" * 2000)
        self.assertEqual(len(calls), n, "a blocked call must not reach the API")

    def test_settles_to_real_cost(self):
        b = budget()
        Claude("k", SONNET, b, claude_post(1000, 500)).ask("", "hello")
        self.assertAlmostEqual(b.spent(), cost_usd(SONNET, 1000, 500))

    def test_rejection_refunds_but_timeout_does_not(self):
        def fail(err):
            def post(*a, **k): raise err
            return post
        b = budget()
        with self.assertRaises(Rejected):
            Claude("k", SONNET, b, fail(Rejected("400"))).ask("", "hi")
        self.assertAlmostEqual(b.spent(), 0)
        with self.assertRaises(ModelError):
            Claude("k", SONNET, b, fail(ModelError("timeout"))).ask("", "hi")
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


class GeminiBudgetTests(unittest.TestCase):
    def test_an_answer_that_was_cut_off_is_asked_again_with_more_room(self):
        rooms = []

        def post(url, headers, body, timeout=0):
            rooms.append(body["generationConfig"]["maxOutputTokens"])
            return {"usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5}, "candidates": [{"finishReason": "MAX_TOKENS"} if len(rooms) == 1 else {"finishReason": "STOP", "content": {"parts": [{"text": "done"}]}}]}
        b = self.make()
        self.assertEqual("done", Gemini("k", b, post=post).ask("", "hi", 1000).text)
        self.assertEqual([1000, 2000], rooms)

    def setUp(self):
        self.ledger = FileLedger(Path(tempfile.mkdtemp()) / "b.json")

    def make(self, cap=20.0, provider="gemini"):
        return Budget(self.ledger, cap, lambda: "2027-01", provider)

    @staticmethod
    def post(usage, calls=None, text='{"ok": true}'):
        def post(url, headers, body, timeout=0):
            if calls is not None:
                calls.append(url)
            return {"candidates": [{"content": {"parts": [{"text": text}]}}] if text else [], "usageMetadata": usage}
        return post

    def test_cost_includes_thinking_and_is_separate_from_claude(self):
        b = self.make()
        use = {"promptTokenCount": 1_000_000, "candidatesTokenCount": 60_000, "thoughtsTokenCount": 40_000}
        self.assertAlmostEqual(Gemini("k", b, post=self.post(use)).ask("", "hi").cost_usd, 0.55)
        self.assertAlmostEqual(b.spent(), 0.55)
        self.assertEqual(self.make(provider="claude").spent(), 0)

    def test_no_call_past_the_cap(self):
        calls = []
        with self.assertRaises(BudgetExceeded):
            Gemini("k", self.make(cap=0.001), post=self.post({}, calls)).ask("", "hi")
        self.assertEqual(calls, [])

    def test_blocked_reply_is_still_charged(self):
        b = self.make()
        with self.assertRaises(ModelError):
            Gemini("k", b, post=self.post({"promptTokenCount": 100_000}, text="")).ask("", "hi")
        self.assertAlmostEqual(b.spent(), 0.03)

    def test_rejected_is_free_and_timeout_keeps_reservation(self):
        def fail(e):
            def post(*a, **k):
                raise e
            return post
        b = self.make()
        with self.assertRaises(Rejected):
            Gemini("k", b, post=fail(Rejected("HTTP 429"))).ask("", "hi")
        self.assertAlmostEqual(b.spent(), 0)
        with self.assertRaises(ModelError):
            Gemini("k", b, post=fail(ModelError("timeout"))).ask("", "hi")
        self.assertAlmostEqual(b.spent(), worst_case_usd(GEMINI_LITE, "hi", 4096))

    def test_budgets_cannot_be_swapped(self):
        with self.assertRaises(ValueError):
            Gemini("k", self.make(provider="claude"))
        with self.assertRaises(ValueError):
            Claude("k", HAIKU, self.make())

    def test_gemini_cap_leaves_claude_alone_and_untrusted(self):
        r = cc.CrossChecker(Gemini("k", self.make(cap=0)), Fake(v())).run([CAND])[0]
        self.assertEqual((r.tag, set(r.opinions)), (cc.NOT_CROSS_CHECKED, {"second"}))
        self.assertNotEqual(cc.signal_level(r, CAND), "Confirmed")


class SavingTests(unittest.TestCase):
    def test_modes_step_down_before_the_cap(self):
        d = lambda day: datetime(2026, 12, day, tzinfo=timezone.utc)
        self.assertEqual(choose_mode(1, 20, d(20)), "full")
        self.assertEqual(choose_mode(8, 20, d(9)), "economy")   # on pace for $31
        self.assertEqual(choose_mode(1, 20, d(2)), "full")      # too early to project
        self.assertEqual(choose_mode(12, 20, d(30)), "economy")
        self.assertEqual(choose_mode(19.7, 20, d(30)), "gemini_only")

    def test_cached_instructions_cost_less_and_are_priced(self):
        self.assertAlmostEqual(cost_usd(SONNET, 0, 0, cache_read=1_000_000), 0.10)
        self.assertAlmostEqual(cost_usd(HAIKU, 0, 0, cache_write=100_000), 0.0125)
        calls = []
        c = Claude("k", SONNET, budget(), claude_post(calls=calls))
        c.ask("short", "x"); c.ask("long " * 600, "x")
        self.assertNotIn("cache_control", calls[0]["system"][0])
        self.assertIn("cache_control", calls[1]["system"][0])

    def test_unchanged_evidence_is_not_sent_again(self):
        a, b, cache = Fake(v()), Fake(v()), {}
        cc.CrossChecker(a, b, cache=cache).run([CAND])
        again = cc.CrossChecker(a, b, cache=cache).run([CAND])[0]
        self.assertEqual((len(a.prompts), len(b.prompts), again.tag), (1, 1, cc.AGREED))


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
        self.assertEqual((r.tag, r.final), (cc.NO_QUOTE, None))
        self.assertEqual(cc.signal_level(r, CAND), "Unconfirmed")

    def test_counts_are_sent_apart_from_quotable_text(self):
        c = cc.Candidate("t1", "T", [{"kind": "count", "text": "Papers: 80", "url": ""}] + CAND.evidence)
        a = Fake(v())
        cc.CrossChecker(a, Fake(v())).run([c])
        row = json.loads(a.prompts[0].split("<evidence>\n")[-1].split("\n</evidence>")[0])[0]
        self.assertEqual(row["measured_by_code"], ["Papers: 80"])
        self.assertNotIn("count", {e["kind"] for e in row["evidence"]})

    def test_blind_answers_are_kept(self):
        r = self.one(Fake(v(), v()), Fake(v(False), v()))
        self.assertFalse(r.blind["second"].is_signal)
        self.assertTrue(r.opinions["second"].is_signal)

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
