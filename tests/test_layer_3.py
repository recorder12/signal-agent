import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

from signal_agent import layer_3 as lc

TEXT = (Path(__file__).parent / "fixtures/bfs_sample.csv").read_text()


class Layer3(unittest.TestCase):
    def setUp(self):
        self.s = lc.summarize_bfs(lc.parse_bfs(TEXT))
        self.by = {x["code"]: x for x in self.s["sectors"]}

    def test_known_numbers(self):
        info = self.by["NAICS51"]
        self.assertEqual(self.s["latest_month"], "2026-11")
        self.assertEqual((info["applications_3m"], info["yoy_3m"], info["employer_yoy_3m"], info["yoy_1m"]),
                         (41758, 52.4, -3.6, 56.8))
        self.assertTrue(info["diverging"])
        self.assertEqual(self.by["TOTAL"]["applications_3m"], 1412944)
        self.assertEqual(self.by["TOTAL"]["employer_yoy_3m"], 2.9)

    def test_missing_months_give_none_not_zero(self):
        self.assertIsNone(self.by["NAICS51"]["yoy_12m"])

    def test_month_math(self):
        self.assertEqual(lc.back((2026, 2), 3), (2025, 11))
        self.assertEqual(lc.back((2026, 12), 12), (2025, 12))

    def test_source_error_keeps_last_good_data(self):
        old = {"census": self.s, "sources": {"census": {"status": "ok", "checked_at": "2026-12-20"}}}
        def down(url): raise lc.SourceError("HTTP 500")
        with patch.object(lc, "fetch", down):
            r = lc.run(old, datetime(2026, 12, 25, tzinfo=timezone.utc))
        self.assertEqual(r["sources"]["census"]["status"], "source_error")
        self.assertEqual(r["sources"]["census"]["checked_at"], "2026-12-20")
        self.assertEqual(r["census"], self.s)
        self.assertIsNone(r["connecticut"])

    def test_connecticut_window(self):
        seen = []
        def counts(a, b):
            seen.append((a, b))
            return {"513210": ("Software Publishers", 304 if a.startswith("2026") else 50),
                    "812199": ("Other Personal Care", 30 if a.startswith("2026") else 60)}
        r = lc.summarize_ct(date(2026, 12, 25), counts)
        self.assertEqual(seen, [("2026-09-01", "2026-12-01"), ("2025-09-01", "2025-12-01")])
        self.assertEqual(r["rising"][0]["yoy"], 508.0)
        self.assertEqual([x["code"] for x in r["falling"]], ["812199"])

    def test_layout_change_is_an_error(self):
        with self.assertRaises(lc.SourceError):
            lc.parse_bfs("a,b\n1,2\n")


if __name__ == "__main__":
    unittest.main()
