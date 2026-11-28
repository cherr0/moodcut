"""배경 빼기 · 알파 정리 · 외곽선 · 닫힌 안쪽 메우기 · 배경색 고르기."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

BG_CANDIDATES = [(0, 255, 0), (255, 0, 255), (0, 0, 255)]


def has_alpha(img: Image.Image) -> bool:
    if img.mode not in ("RGBA", "LA", "PA") and "transparency" not in img.info:
        return False
    return img.convert("RGBA").getchannel("A").getextrema()[0] < 250


def clean_alpha(img: Image.Image, low: int = 12, high: int = 240) -> Image.Image:
    a = np.array(img.convert("RGBA"))
    al = a[:, :, 3]
    lo = al <= low
    al[al >= high] = 255
    al[lo] = 0
    a[lo, :3] = 0
    return Image.fromarray(a, "RGBA")


def pick_bg_color(reference: Image.Image) -> tuple:
    a = np.array(reference.convert("RGBA")).reshape(-1, 4)
    px = a[a[:, 3] > 128][:, :3].astype(np.int32)
    if len(px) == 0:
        return BG_CANDIDATES[0]
    if len(px) > 20000:
        px = px[:: len(px) // 20000]
    best, best_d = BG_CANDIDATES[0], -1.0
    for c in BG_CANDIDATES:
        d = float(np.sqrt(((px - np.array(c)) ** 2).sum(axis=1)).min())
        if d > best_d:
            best, best_d = c, d
    return best


def detect_bg_color(img: Image.Image, requested: tuple, band: int = 4,
                    agree: float = 0.7, near=110) -> tuple:
    """테두리에서 실제 배경색을 읽는다. 모델이 시킨 색을 그대로 칠하지 않는 일이 잦다.
    투명한 테두리는 보지 않는다(알파를 지운 RGB는 검정이라 선을 배경으로 잡는다).
    테두리가 한 색으로 모이지 않거나 시킨 색과 멀면 시킨 색을 그대로 쓴다.
    near=None이면 거리 조건을 보지 않는다. 무슨 색을 시켰는지 모를 때 쓴다."""
    rgba = np.array(img.convert("RGBA"))
    bands = [rgba[:band], rgba[-band:], rgba[:, :band], rgba[:, -band:]]
    edge = np.concatenate([b.reshape(-1, 4) for b in bands])
    edge = edge[edge[:, 3] >= 250][:, :3]
    if len(edge) < 16:
        return tuple(requested)
    med = np.median(edge, axis=0)
    same = (np.abs(edge.astype(np.int16) - med).max(axis=1) <= 24).mean()
    far = float(np.sqrt(((med - np.array(requested, dtype=float)) ** 2).sum()))
    ok = same >= agree and (near is None or far <= near)
    return tuple(int(v) for v in med) if ok else tuple(requested)


def reference_bytes(path, max_side: int = 1536) -> bytes:
    """참조 그림을 실제 PNG 바이트로 만든다. 원본이 JPG여도 보내는 형식과 어긋나지 않고,
    너무 큰 그림은 줄여 요청 본문이 한도에 걸리지 않게 한다."""
    import io
    with Image.open(path) as im:
        im = im.convert("RGBA")
        if max(im.size) > max_side:
            im.thumbnail((max_side, max_side), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def chroma_to_alpha(img: Image.Image, rgb: tuple, tol: int = 60) -> Image.Image:
    a = np.array(img.convert("RGBA")).astype(np.float32)
    d = np.sqrt(((a[:, :, :3] - np.array(rgb, dtype=np.float32)) ** 2).sum(axis=2))
    alpha = np.clip((d - tol) / tol, 0.0, 1.0) * 255.0
    a[:, :, 3] = np.minimum(a[:, :, 3], alpha)
    out = a.astype(np.uint8)
    out[out[:, :, 3] == 0, :3] = 0
    return Image.fromarray(out, "RGBA")


def _outside_mask(alpha: np.ndarray, solid: int = 250) -> np.ndarray:
    """가장자리에서 불투명하지 않은 픽셀로 이어진 바깥 영역(True). 불투명 선에 막힌 안쪽은 False."""
    h, w = alpha.shape
    free = np.zeros((h + 2, w + 2), dtype=np.uint8)
    free[1:-1, 1:-1] = np.where(alpha < solid, 255, 0)
    free[0, :] = free[-1, :] = 255
    free[:, 0] = free[:, -1] = 255
    m = Image.fromarray(free, "L").copy()  # fromarray 결과는 버퍼를 공유해 floodfill이 반영되지 않는다
    ImageDraw.floodfill(m, (0, 0), 128, thresh=0)
    return (np.array(m) == 128)[1:-1, 1:-1]


def fill_enclosed(img: Image.Image, alpha_min: int = 25) -> Image.Image:
    rgba = img.convert("RGBA")
    a = np.array(rgba)
    al = a[:, :, 3]
    inside = (~_outside_mask(al)) & (al >= alpha_min) & (al < 250)
    if not inside.any():
        return rgba
    white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    white.alpha_composite(rgba)
    w = np.array(white)
    a[inside] = w[inside]
    return Image.fromarray(a, "RGBA")


def add_outline(img: Image.Image, width: int = 8) -> Image.Image:
    rgba = img.convert("RGBA")
    canvas = Image.new("RGBA", (rgba.width + 2 * width, rgba.height + 2 * width), (255, 255, 255, 0))
    canvas.paste(rgba, (width, width))
    solid = canvas.getchannel("A").point(lambda v: 255 if v > 40 else 0)
    grown = solid.filter(ImageFilter.MaxFilter(2 * width + 1))
    out = Image.new("RGBA", canvas.size, (255, 255, 255, 0))
    out.putalpha(grown)
    out.alpha_composite(canvas)
    return out
