from __future__ import annotations

import unittest

from PIL import Image, ImageDraw

from tests import PRESETS  # noqa: F401
from mclib import imaging


def ring_image():
    """왼쪽 고리 안은 반투명 유리(알파 120), 오른쪽 고리 안은 알파 0 구멍."""
    im = Image.new("RGBA", (300, 150), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((20, 20, 130, 130), fill=(200, 220, 255, 120), outline=(0, 0, 0, 255), width=8)
    d.ellipse((170, 20, 280, 130), fill=(0, 0, 0, 0), outline=(0, 0, 0, 255), width=8)
    return im


class ImagingTest(unittest.TestCase):
    def test_has_alpha(self):
        self.assertFalse(imaging.has_alpha(Image.new("RGB", (8, 8))))
        self.assertFalse(imaging.has_alpha(Image.new("RGBA", (8, 8), (1, 2, 3, 255))))
        self.assertTrue(imaging.has_alpha(Image.new("RGBA", (8, 8), (1, 2, 3, 0))))

    def test_clean_alpha_thresholds(self):
        im = Image.new("RGBA", (3, 1))
        im.putdata([(9, 9, 9, 10), (9, 9, 9, 245), (9, 9, 9, 128)])
        c = imaging.clean_alpha(im)
        out = [c.getpixel((i, 0)) for i in range(3)]
        self.assertEqual(out[0], (0, 0, 0, 0))
        self.assertEqual(out[1][3], 255)
        self.assertEqual(out[2][3], 128)

    def test_pick_bg_avoids_reference_colors(self):
        green = Image.new("RGBA", (40, 40), (10, 240, 10, 255))
        self.assertNotEqual(imaging.pick_bg_color(green), (0, 255, 0))
        magenta = Image.new("RGBA", (40, 40), (250, 5, 250, 255))
        self.assertNotEqual(imaging.pick_bg_color(magenta), (255, 0, 255))

    def test_chroma_to_alpha(self):
        im = Image.new("RGB", (100, 100), (0, 255, 0))
        ImageDraw.Draw(im).ellipse((30, 30, 70, 70), fill=(220, 30, 30))
        out = imaging.chroma_to_alpha(im, (0, 255, 0))
        self.assertEqual(out.getpixel((2, 2))[3], 0)
        self.assertEqual(out.getpixel((50, 50)), (220, 30, 30, 255))

    def test_fill_enclosed_keeps_holes(self):
        out = imaging.fill_enclosed(ring_image())
        glass = out.getpixel((75, 75))
        self.assertEqual(glass[3], 255)
        self.assertTrue(all(c >= 200 for c in glass[:3]), glass)
        self.assertEqual(out.getpixel((225, 75))[3], 0)
        self.assertEqual(out.getpixel((2, 2))[3], 0)

    def test_semi_transparent_outside_stays(self):
        im = ring_image()
        ImageDraw.Draw(im).ellipse((135, 135, 165, 148), fill=(90, 90, 90, 120))
        out = imaging.fill_enclosed(im)
        self.assertEqual(out.getpixel((150, 141))[3], 120)
        self.assertEqual(out.getpixel((75, 75))[3], 255)

    def test_add_outline_grows_canvas_and_is_white(self):
        im = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
        im.paste((220, 30, 30, 255), (30, 30, 70, 70))
        out = imaging.add_outline(im, width=8)
        self.assertEqual(out.size, (116, 116))
        self.assertEqual(out.getpixel((58, 58)), (220, 30, 30, 255))
        self.assertEqual(out.getpixel((8 + 26, 58)), (255, 255, 255, 255))
        self.assertEqual(out.getpixel((1, 1))[3], 0)


if __name__ == "__main__":
    unittest.main()
