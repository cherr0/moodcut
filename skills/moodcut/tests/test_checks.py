from __future__ import annotations

import unittest

from tests import fixtures
from mclib import checks, split


def codes(issues):
    return [i["code"] for i in issues]


def all_cell_codes(cell_issues):
    return sorted({c for v in cell_issues.values() for c in codes(v)})


class ChecksTest(unittest.TestCase):
    def test_min_content_px_scales_with_sheet(self):
        self.assertEqual(checks.min_content_px(1024, 1024, [3, 3, 3]), 160)   # 바닥값
        self.assertEqual(checks.min_content_px(1254, 1254, [3, 3, 3]), 188)
        self.assertEqual(checks.min_content_px(1536, 1152, [4, 4, 4]), 172)
        self.assertEqual(checks.min_content_px(1024, 1024, [1]), 400)         # 윗값
        self.assertLess(checks.min_content_px(1254, 1254, [3, 3, 3]), 1254 / 3 * 0.7)

    def test_clean_sheet_passes(self):
        img = fixtures.synthetic_sheet([3, 3, 3])
        self.assertEqual(checks.check_sheet(img, expected=9), [])
        cells = split.split_sheet(img, [3, 3, 3])
        ci = checks.check_cells(cells)
        self.assertEqual(all_cell_codes(ci), [])
        self.assertEqual(checks.sheet_verdict([], ci), "ok")

    def test_checker_detected(self):
        found = codes(checks.check_sheet(fixtures.synthetic_sheet([3, 3, 3], checker=True)))
        self.assertIn("FAKE_CHECKER", found)
        self.assertIn("NO_ALPHA", found)

    def test_opaque_corner(self):
        img = fixtures.synthetic_sheet([2, 2])
        img.paste((255, 255, 255, 255), (0, 0, 10, 10))
        self.assertIn("OPAQUE_CORNER", codes(checks.check_sheet(img)))

    def test_empty_cell(self):
        cells = split.split_sheet(fixtures.synthetic_sheet([3, 3, 3], drop={4}), [3, 3, 3])
        self.assertIn("EMPTY_CELL", codes(checks.check_cells(cells)[4]))

    def test_count_mismatch_fails_whole_sheet(self):
        img = fixtures.synthetic_sheet([3, 3, 3], drop={2}, merge=(4, 5))
        cells = split.split_sheet(img, [3, 3, 3])
        sheet_issues = checks.check_sheet(img, expected=9)
        self.assertIn("COUNT_MISMATCH", codes(sheet_issues))
        self.assertEqual(checks.sheet_verdict(sheet_issues, checks.check_cells(cells)), "whole")

    def test_single_empty_cell_fails_whole_sheet(self):
        img = fixtures.synthetic_sheet([3, 3, 3], drop={8})
        cells = split.split_sheet(img, [3, 3, 3])
        self.assertEqual(checks.sheet_verdict(checks.check_sheet(img), checks.check_cells(cells)), "whole")

    def test_touching_cut_fails_only_that_cell(self):
        img = fixtures.synthetic_sheet([3, 3, 3], merge=(4, 5))
        cells = split.split_sheet(img, [3, 3, 3])
        ci = checks.check_cells(cells)
        self.assertIn("TOUCHES_CUT", codes(ci[4]))
        self.assertEqual(codes(ci[0]), [])
        self.assertEqual(checks.sheet_verdict(checks.check_sheet(img), ci), "cells")

    def test_near_duplicate_is_warning(self):
        img = fixtures.synthetic_sheet([3, 3, 3], same=(0, 1))
        ci = checks.check_cells(split.split_sheet(img, [3, 3, 3]))
        dup = [i for i in ci[1] if i["code"] == "NEAR_DUPLICATE"]
        self.assertEqual(len(dup), 1)
        self.assertEqual(dup[0]["level"], "warn")
        self.assertEqual(codes(ci[0]), [])
        self.assertEqual(checks.sheet_verdict([], ci), "ok")

    def test_too_small(self):
        cells = split.split_sheet(fixtures.synthetic_sheet([2, 2], cell=200, gap=60), [2, 2])
        self.assertIn("TOO_SMALL", codes(checks.check_cells(cells, min_px=300)[0]))


if __name__ == "__main__":
    unittest.main()
