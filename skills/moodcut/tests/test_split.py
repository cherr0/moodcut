from __future__ import annotations

import unittest

import numpy as np

from tests import fixtures
from mclib import split


def main_color(img):
    a = np.array(img.convert("RGBA")).reshape(-1, 4)
    a = a[a[:, 3] > 200][:, :3]
    vals, counts = np.unique(a, axis=0, return_counts=True)
    return tuple(int(v) for v in vals[counts.argmax()])


class SplitTest(unittest.TestCase):
    def test_find_cuts_prefers_empty_run(self):
        prof = np.array([5] * 40 + [0] * 20 + [5] * 40)
        self.assertEqual(split.find_cuts(prof, 2), [50])

    def test_find_cuts_falls_back_to_minimum(self):
        prof = np.array([9] * 45 + [2] + [9] * 54)
        self.assertEqual(split.find_cuts(prof, 2), [45])

    def test_split_full_sheet(self):
        cells = split.split_sheet(fixtures.synthetic_sheet([3, 3, 3]), [3, 3, 3])
        self.assertEqual(len(cells), 9)
        for c in cells:
            self.assertIsNotNone(c["image"])
            self.assertEqual(c["figures"], 1)
            self.assertFalse(c["touches_cut"])

    def test_split_ragged_keeps_order(self):
        cells = split.split_sheet(fixtures.synthetic_sheet([3, 2]), [3, 2])
        self.assertEqual([c["index"] for c in cells], [0, 1, 2, 3, 4])
        for c in cells:
            self.assertEqual(main_color(c["image"]), fixtures.COLORS[c["index"]])

    def test_cell_image_has_padding(self):
        c = split.split_sheet(fixtures.synthetic_sheet([2, 2]), [2, 2], pad=16)[0]
        a = np.array(c["image"])[:, :, 3]
        self.assertEqual(a[:16].max(), 0)
        self.assertEqual(a[:, :16].max(), 0)

    def test_empty_cell_has_no_image(self):
        cells = split.split_sheet(fixtures.synthetic_sheet([3, 3, 3], drop={4}), [3, 3, 3])
        self.assertIsNone(cells[4]["image"])
        self.assertEqual(cells[4]["figures"], 0)


if __name__ == "__main__":
    unittest.main()
