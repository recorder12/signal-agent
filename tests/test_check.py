import io, os, unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from signal_agent import check
from signal_agent.models import ModelError, Rejected

class Check(unittest.TestCase):
    def test_missing_secrets_are_named(self):
        out = io.StringIO()
        with patch.dict(os.environ, {}, clear=True), redirect_stdout(out):
            self.assertEqual(check.main(), 1)
        for name in ("MONGODB_URI", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
            self.assertIn(name, out.getvalue())

    def test_bad_address_never_prints_the_password(self):
        out = io.StringIO()
        with patch.dict(os.environ, {"MONGODB_URI": "mongodb://me:hunter2@@bad:x/"}, clear=True), redirect_stdout(out):
            check.main()
        self.assertNotIn("hunter2", out.getvalue())
        self.assertIn("FAIL MongoDB", out.getvalue())

    def test_hints(self):
        self.assertIn("copy the key again", check.model_hint(Rejected("HTTP 401: x"), "K"))
        self.assertIn("no credit", check.model_hint(Rejected("HTTP 400: Your credit balance is too low"), "K"))
        self.assertEqual(check.model_hint(ModelError("timed out"), "K"), "ModelError")

if __name__ == "__main__":
    unittest.main()
