from __future__ import annotations

import unittest

from tests import PRESETS  # noqa: F401  (경로 설정)
from mclib import plan


class PlanTest(unittest.TestCase):
    def test_layout_full_and_ragged(self):
        self.assertEqual(plan.layout_for(9, 3), [3, 3, 3])
        self.assertEqual(plan.layout_for(5, 3), [3, 2])
        self.assertEqual(plan.layout_for(2, 3), [2])
        self.assertEqual(plan.layout_for(7, 4), [4, 3])
        self.assertEqual(plan.layout_for(1, 3), [1])

    def test_make_sheets_counts(self):
        ids = [f"e{i}" for i in range(14)]
        sh = plan.make_sheets(ids, "3x3")
        self.assertEqual([s["layout"] for s in sh], [[3, 3, 3], [3, 2]])
        self.assertEqual(sh[0]["emotions"], ids[:9])
        self.assertEqual(sh[1]["emotions"], ids[9:])
        self.assertEqual([s["id"] for s in sh], ["s01", "s02"])

    def test_make_sheets_grid_4x3_and_2x2(self):
        self.assertEqual([s["layout"] for s in plan.make_sheets([str(i) for i in range(12)], "4x3")], [[4, 4, 4]])
        self.assertEqual([s["layout"] for s in plan.make_sheets([str(i) for i in range(5)], "2x2")], [[2, 2], [1]])

    def test_empty_list_gives_no_sheets(self):
        self.assertEqual(plan.make_sheets([], "3x3"), [])

    def test_retry_prefix(self):
        self.assertEqual(plan.make_sheets(["a", "b"], "3x3", prefix="r1-")[0]["id"], "r1-01")

    def test_start_offsets_ids(self):
        self.assertEqual([s["id"] for s in plan.make_sheets(["a"] * 10, "3x3", start=3)], ["s03", "s04"])

    def test_summary_billing(self):
        self.assertEqual(plan.summary([{}] * 2, "subscription"),
                         {"requests": 2, "connection": "subscription", "billing": "quota"})
        self.assertEqual(plan.summary([{}], "openai")["billing"], "credit")
        self.assertEqual(plan.summary([{}], "gemini")["billing"], "credit")
        self.assertEqual(plan.summary([{}], "mock")["billing"], "free")


if __name__ == "__main__":
    unittest.main()
