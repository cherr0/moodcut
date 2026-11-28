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

    def test_detect_bg_color_uses_border(self):
        # 모델이 시킨 색과 조금 다르게 칠해도 테두리에서 실제 색을 읽는다
        im = Image.new("RGB", (120, 120), (40, 220, 60))
        ImageDraw.Draw(im).ellipse((30, 30, 90, 90), fill=(220, 30, 30))
        self.assertEqual(imaging.detect_bg_color(im, (0, 255, 0)), (40, 220, 60))

    def test_detect_bg_color_falls_back_when_border_is_busy(self):
        im = Image.new("RGB", (120, 120), (0, 255, 0))
        ImageDraw.Draw(im).rectangle((0, 0, 119, 59), fill=(10, 10, 200))  # 테두리 절반이 다른 색
        self.assertEqual(imaging.detect_bg_color(im, (0, 255, 0)), (0, 255, 0))

    def test_detect_bg_color_ignores_transparent_border(self):
        # clean_alpha를 거친 그림은 투명 픽셀 RGB가 검정이다. 그걸 배경색으로 잡으면 선이 지워진다
        im = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
        ImageDraw.Draw(im).ellipse((30, 30, 90, 90), fill=(220, 30, 30, 255), outline=(20, 20, 20, 255), width=6)
        self.assertEqual(imaging.detect_bg_color(im, (0, 255, 0)), (0, 255, 0))

    def test_detect_bg_color_rejects_a_colour_far_from_the_request(self):
        # 모델이 테두리에 흰 여백을 그린 경우. 흰색을 배경으로 잡으면 캐릭터의 흰 부분이 뚫린다
        im = Image.new("RGB", (120, 120), (255, 255, 255))
        ImageDraw.Draw(im).ellipse((30, 30, 90, 90), fill=(0, 255, 0))
        self.assertEqual(imaging.detect_bg_color(im, (0, 255, 0)), (0, 255, 0))

    def test_chroma_to_alpha_with_detected_color(self):
        im = Image.new("RGB", (120, 120), (40, 220, 60))
        ImageDraw.Draw(im).ellipse((30, 30, 90, 90), fill=(220, 30, 30))
        out = imaging.chroma_to_alpha(im, imaging.detect_bg_color(im, (0, 255, 0)))
        self.assertEqual(out.getpixel((2, 2))[3], 0)
        self.assertEqual(out.getpixel((60, 60)), (220, 30, 30, 255))

    def test_reference_bytes_is_png_and_capped(self):
        import io, tempfile, os
        with tempfile.TemporaryDirectory() as t:
            jpg = os.path.join(t, "ref.jpg")
            Image.new("RGB", (3000, 2000), (12, 34, 56)).save(jpg)
            data = imaging.reference_bytes(jpg, max_side=1536)
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        out = Image.open(io.BytesIO(data))
        self.assertEqual(max(out.size), 1536)
        self.assertEqual(out.mode, "RGBA")

    def test_reference_bytes_keeps_small_image(self):
        import io, tempfile, os
        with tempfile.TemporaryDirectory() as t:
            png = os.path.join(t, "ref.png")
            Image.new("RGBA", (200, 100), (0, 0, 0, 0)).save(png)
            out = Image.open(io.BytesIO(imaging.reference_bytes(png)))
        self.assertEqual(out.size, (200, 100))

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
