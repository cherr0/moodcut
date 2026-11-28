"""투명 시트를 칸별 그림으로 자른다. 줄 경계를 먼저 찾고, 줄마다 열 경계를 찾는다."""
from __future__ import annotations

import numpy as np
from PIL import Image

from . import imaging

SOLID = 40          # 내용으로 보는 알파 하한
SECOND_FIGURE = 0.35  # 가장 큰 덩어리 대비 이 비율 이상이면 그림 하나로 센다


def find_cuts(profile: np.ndarray, k: int, reach_ratio: float = 0.12) -> list:
    """profile을 k조각으로 나누는 경계 k-1개."""
    n = len(profile)
    reach = max(2, int(n * reach_ratio))
    cuts = []
    for i in range(1, k):
        nominal = n * i // k
        lo, hi = max(1, nominal - reach), min(n - 1, nominal + reach)
        best_len, best_mid, run, start = 0, None, 0, lo
        for x in range(lo, hi + 1):
            if profile[x] == 0:
                if run == 0:
                    start = x
                run += 1
                if run > best_len:
                    best_len, best_mid = run, start + run // 2
            else:
                run = 0
        if best_mid is None:
            seg = profile[lo:hi + 1]
            best_mid = lo + int(np.argmin(seg))
        cuts.append(best_mid)
    return cuts


def label_blobs(mask: np.ndarray) -> list:
    """True 덩어리(4-이웃)마다 (면적, (x0, y0, x1, y1))."""
    from PIL import ImageDraw
    arr = np.where(mask, 255, 0).astype(np.uint8)
    blobs = []
    while True:
        flat = np.flatnonzero(arr == 255)
        if flat.size == 0:
            return blobs
        y, x = divmod(int(flat[0]), arr.shape[1])
        im = Image.fromarray(arr, "L").copy()  # 버퍼 공유를 끊어야 floodfill이 반영된다
        ImageDraw.floodfill(im, (x, y), 100, thresh=0)
        arr = np.array(im)
        sel = arr == 100
        ys, xs = np.nonzero(sel)
        blobs.append((int(sel.sum()), (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)))
        arr[sel] = 0


def figure_count(mask: np.ndarray, scale: int = 4, ratio: float = SECOND_FIGURE) -> int:
    if not mask.any():
        return 0
    small = Image.fromarray(np.where(mask, 255, 0).astype(np.uint8), "L")
    small = small.resize((max(1, mask.shape[1] // scale), max(1, mask.shape[0] // scale)), Image.BOX)
    areas = sorted((a for a, _ in label_blobs(np.array(small) > 60)), reverse=True)
    if not areas:
        return 0
    return sum(1 for a in areas if a >= areas[0] * ratio)


def _extent(profile: np.ndarray) -> tuple:
    nz = np.flatnonzero(profile)
    return (int(nz[0]), int(nz[-1]) + 1) if nz.size else (0, len(profile))


def _bounds(profile: np.ndarray, k: int, total: int) -> list:
    a, b = _extent(profile)
    cuts = [a + c for c in find_cuts(profile[a:b], k)] if k > 1 else []
    return [0] + cuts + [total]


def split_sheet(img: Image.Image, layout: list, pad: int = 16) -> list:
    clean = imaging.clean_alpha(img)
    alpha = np.array(clean)[:, :, 3]
    mask = alpha > SOLID
    h, w = mask.shape
    ys = _bounds(mask.sum(axis=1), len(layout), h)
    cells, idx = [], 0
    for r, k in enumerate(layout):
        y0, y1 = ys[r], ys[r + 1]
        xs = _bounds(mask[y0:y1].sum(axis=0), k, w)
        for c in range(k):
            x0, x1 = xs[c], xs[c + 1]
            m = mask[y0:y1, x0:x1]
            cell = {"index": idx, "box": (x0, y0, x1, y1), "image": None, "touches_cut": False, "figures": 0}
            if m.any():
                yy, xx = np.nonzero(m)
                bx0, by0, bx1, by1 = int(xx.min()), int(yy.min()), int(xx.max()) + 1, int(yy.max()) + 1
                cell["touches_cut"] = bx0 <= 1 or by0 <= 1 or bx1 >= m.shape[1] - 1 or by1 >= m.shape[0] - 1
                cell["figures"] = figure_count(m)
                part = clean.crop((x0 + bx0, y0 + by0, x0 + bx1, y0 + by1))
                canvas = Image.new("RGBA", (part.width + 2 * pad, part.height + 2 * pad), (0, 0, 0, 0))
                canvas.paste(part, (pad, pad))
                cell["image"] = canvas
            cells.append(cell)
            idx += 1
    return cells
