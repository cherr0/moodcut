from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests import PRESETS  # noqa: F401
from mclib import ledger


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wd = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_latest_wins_per_kind(self):
        ledger.append(self.wd, "sheet", "s01", "planned", emotions=["joy"])
        ledger.append(self.wd, "sheet", "s01", "generated")
        ledger.append(self.wd, "emotion", "joy", "generated", sheet="s01")
        ledger.append(self.wd, "emotion", "joy", "passed")
        self.assertEqual(ledger.latest(self.wd, "sheet")["s01"]["status"], "generated")
        self.assertEqual(ledger.latest(self.wd, "emotion")["joy"]["status"], "passed")
        self.assertIn("ts", ledger.rows(self.wd)[0])

    def test_attempts_counts_generated(self):
        for _ in range(2):
            ledger.append(self.wd, "emotion", "sad", "generated")
            ledger.append(self.wd, "emotion", "sad", "failed")
        self.assertEqual(ledger.attempts(self.wd, "sad"), 2)
        self.assertEqual(ledger.attempts(self.wd, "joy"), 0)

    def test_broken_line_skipped(self):
        ledger.append(self.wd, "sheet", "s01", "planned")
        with open(self.wd / "log.jsonl", "a", encoding="utf-8") as f:
            f.write("{broken\n")
        ledger.append(self.wd, "sheet", "s02", "planned")
        self.assertEqual([r["id"] for r in ledger.rows(self.wd)], ["s01", "s02"])

    def test_no_file_means_empty(self):
        self.assertEqual(ledger.rows(self.wd), [])


if __name__ == "__main__":
    unittest.main()
