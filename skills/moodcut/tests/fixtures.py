"""시험용 합성 시트. 칸마다 모양 · 색이 다른 도형을 그린다."""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

COLORS = [(230, 80, 80), (80, 160, 230), (240, 190, 60), (120, 200, 120), (180, 110, 220),
          (240, 140, 60), (90, 210, 200), (200, 200, 90), (150, 150, 150), (230, 120, 170),
          (110, 130, 230), (170, 90, 60)]


def figure_box(layout, idx, cell, gap):
    cols = max(layout)
    r, rest = 0, idx
    while rest >= layout[r]:
        rest -= layout[r]
        r += 1
    k = layout[r]
    x0 = gap + (cols - k) * (cell + gap) / 2 + rest * (cell + gap)
    y0 = gap + r * (cell + gap)
    return int(x0), int(y0)


def draw_figure(d, x0, y0, cell, i, color):
    m = cell * 0.1
    d.ellipse((x0 + m, y0 + m, x0 + cell - m, y0 + cell - m), fill=color + (255,), outline=(20, 20, 20, 255), width=6)
    cx, cy = x0 + cell / 2, y0 + cell / 2
    ang = math.radians((i * 40) % 180)
    off = ((i % 3) - 1) * cell * 0.15
    ox, oy = -math.sin(ang) * off, math.cos(ang) * off
    dx, dy = math.cos(ang) * cell * 0.3, math.sin(ang) * cell * 0.3
    d.line((cx + ox - dx, cy + oy - dy, cx + ox + dx, cy + oy + dy), fill=(20, 20, 20, 255), width=int(cell * 0.1))


def synthetic_sheet(layout, cell=400, gap=120, drop=frozenset(), merge=None, checker=False, same=None):
    cols, rows = max(layout), len(layout)
    w, h = cols * cell + (cols + 1) * gap, rows * cell + (rows + 1) * gap
    if checker:
        im = Image.new("RGBA", (w, h), (255, 255, 255, 255))
        d = ImageDraw.Draw(im)
        for y in range(0, h, 16):
            for x in range(0, w, 16):
                if (x // 16 + y // 16) % 2:
                    d.rectangle((x, y, x + 15, y + 15), fill=(204, 204, 204, 255))
    else:
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    n = sum(layout)
    for i in range(n):
        if i in drop:
            continue
        src = same[0] if same and i == same[1] else i
        x0, y0 = figure_box(layout, i, cell, gap)
        draw_figure(d, x0, y0, cell, src, COLORS[src % len(COLORS)])
    if merge:
        (ax, ay), (bx, by) = (figure_box(layout, j, cell, gap) for j in merge)
        d.line((ax + cell / 2, ay + cell / 2, bx + cell / 2, by + cell / 2), fill=(20, 20, 20, 255), width=40)
    return im
