"""테스트 캐릭터 Pip을 코드로 그린다. 권리 문제가 없는 시험용 캐릭터다.

사용: python3 draw_sample.py  (같은 폴더에 test-character.png를 쓴다)
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SIZE = 1024
YELLOW = (250, 200, 70, 255)
GREEN = (110, 190, 90, 255)
LINE = (70, 45, 30, 255)
W = 14


def shape(canvas: Image.Image, draw_mask, fill) -> None:
    """마스크 모양을 채우고 같은 모양을 넓혀 외곽선을 두른다."""
    m = Image.new("L", canvas.size, 0)
    draw_mask(ImageDraw.Draw(m))
    outline = m.filter(ImageFilter.MaxFilter(2 * W + 1))
    canvas.paste(LINE, (0, 0, *canvas.size), outline)
    canvas.paste(fill, (0, 0, *canvas.size), m)


def draw() -> Image.Image:
    c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    for x in (440, 584):  # 다리
        shape(c, lambda d, x=x: d.ellipse((x - 55, 820, x + 55, 905), fill=255), YELLOW)
    for x0, x1 in ((215, 330), (694, 809)):  # 팔
        shape(c, lambda d, a=x0, b=x1: d.ellipse((a, 590, b, 690), fill=255), YELLOW)
    shape(c, lambda d: (d.ellipse((262, 400, 762, 880), fill=255), d.polygon([(512, 230), (300, 560), (724, 560)], fill=255)), YELLOW)
    shape(c, lambda d: (d.ellipse((520, 150, 640, 215), fill=255), d.rectangle((505, 195, 525, 245), fill=255)), GREEN)
    d = ImageDraw.Draw(c)
    for x in (445, 579):  # 눈
        d.ellipse((x - 22, 600, x + 22, 644), fill=LINE)
    d.arc((470, 640, 554, 710), start=20, end=160, fill=LINE, width=10)  # 입
    return c


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "test-character.png"
    draw().save(out)
    print(out)
