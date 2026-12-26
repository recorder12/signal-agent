import json, tempfile, unittest
from pathlib import Path
from signal_agent import activity

def state(month, status="ok", changed=False):
    return {"run_at": "2026-12-28T14:17:00+00:00",
            "sources": {"census": {"status": status}, "connecticut": {"status": "source_error"}},
            "census": {"latest_month": month, "sectors": [{"code": "NAICS51", "name": "Information", "direction_changed": changed}]},
            "connecticut": None}

class Activity(unittest.TestCase):
    def test_new_month_same_month_and_error(self):
        kinds = lambda a, b: [e["kind"] for e in activity.layer_3_events(a, b)]
        self.assertEqual(kinds(state("2026-11"), state("2026-12", changed=True)), ["error", "change"])
        self.assertEqual(kinds(state("2026-12"), state("2026-12")), ["error", "check"])
        self.assertEqual(kinds(state("2026-12"), state("2026-12", "source_error")), ["error", "error"])

    def test_newest_first(self):
        p = Path(tempfile.mkdtemp()) / "a.json"
        activity.append(p, [{"n": 1}]); activity.append(p, [{"n": 2}])
        self.assertEqual([e["n"] for e in json.loads(p.read_text())], [2, 1])

if __name__ == "__main__":
    unittest.main()
