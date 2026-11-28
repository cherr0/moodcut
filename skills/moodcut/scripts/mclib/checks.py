"""자동 검수. 캐릭터 특징 유지와 감정 전달은 에이전트가 눈으로 본다."""
from __future__ import annotations

import numpy as np
from PIL import Image

from . import imaging, split


def issue(code: str, detail: str, level: str = "fail") -> dict:
    return {"code": code, "detail": detail, "level": level}


def _two_means(g: np.ndarray):
    lo, hi = float(g.min()), float(g.max())
    for _ in range(8):
        mid = (lo + hi) / 2
        m = g > mid
        if m.all() or (~m).all():
            return None
        lo, hi = float(g[~m].mean()), float(g[m].mean())
    return lo, hi


def _is_checker(g: np.ndarray) -> bool:
    lh = _two_means(g)
    if lh is None or lh[1] - lh[0] < 6:
        return False
    b = g > (lh[0] + lh[1]) / 2
    if not 0.25 <= b.mean() <= 0.75:
        return False
    runs = []
    for row in b:
        edges = np.flatnonzero(np.diff(row.astype(np.int8))) + 1
        runs += [int(r) for r in np.diff(edges) if r >= 4]
    if len(runs) < 6:
        return False
    t0 = int(np.median(runs))
    h, w = b.shape
    for t in (t0 - 1, t0, t0 + 1):
        if t < 4 or h < 2 * t + 1 or w < 2 * t + 1:
            continue
        score = min((b[:, :-t] != b[:, t:]).mean(), (b[:, :-2 * t] == b[:, 2 * t:]).mean(),
                    (b[:-t] != b[t:]).mean(), (b[:-2 * t] == b[2 * t:]).mean())
        if score >= 0.9:
            return True
    return False


def check_sheet(img: Image.Image, expected: int | None = None, patch: int = 96) -> list:
    a = np.array(img.convert("RGBA"))
    out = []
    alpha_ok = imaging.has_alpha(img)
    if not alpha_ok:
        out.append(issue("NO_ALPHA", "투명 배경이 아니다(알파 없음 또는 전부 불투명)"))
    else:
        c = min(8, a.shape[0] // 2, a.shape[1] // 2)
        corners = [a[:c, :c], a[:c, -c:], a[-c:, :c], a[-c:, -c:]]
        if any(p[:, :, 3].max() > 12 for p in corners):
            out.append(issue("OPAQUE_CORNER", "시트 모서리가 투명하지 않다"))
    p = min(patch, a.shape[0] // 2, a.shape[1] // 2)
    hits = 0
    for q in (a[:p, :p], a[:p, -p:], a[-p:, :p], a[-p:, -p:]):
        if (q[:, :, 3] >= 250).mean() >= 0.9 and _is_checker(q[:, :, :3].astype(float).mean(axis=2)):
            hits += 1
    if hits >= 2:
        out.append(issue("FAKE_CHECKER", f"투명 대신 체크무늬를 그려 넣었다(모서리 {hits}곳)"))
    if expected is not None and alpha_ok:
        n = split.figure_count(np.array(imaging.clean_alpha(img))[:, :, 3] > split.SOLID)
        if n != expected:
            out.append(issue("COUNT_MISMATCH", f"그림 {n}개, 요청 {expected}개"))
    return out


def min_content_px(width: int, height: int, layout: list, ratio: float = 0.45,
                   floor: int = 160, cap: int = 400) -> int:
    """칸 한 변의 ratio만큼을 최소 크기로 본다. 캔버스가 작으면 통째로 떨어지는 것을 막는다."""
    cell = min(width / max(layout), height / len(layout))
    return int(max(floor, min(cap, cell * ratio)))


def _dct_matrix(n: int) -> np.ndarray:
    k = np.arange(n)[:, None]
    i = np.arange(n)[None, :]
    m = np.cos(np.pi * (2 * i + 1) * k / (2 * n))
    m[0] *= 1 / np.sqrt(2)
    return m * np.sqrt(2 / n)


_D = _dct_matrix(64)


def phash(img: Image.Image) -> np.ndarray:
    rgba = img.convert("RGBA")
    side = max(rgba.size)
    bg = Image.new("RGBA", (side, side), (255, 255, 255, 255))
    bg.alpha_composite(rgba, ((side - rgba.width) // 2, (side - rgba.height) // 2))
    g = np.asarray(bg.convert("L").resize((64, 64), Image.LANCZOS), dtype=np.float64)
    low = (_D @ g @ _D.T)[:16, :16].flatten()[1:]
    return low > np.median(low)


def check_cells(cells: list, min_px: int = 300, dup_bits: int = 20) -> dict:
    out = {c["index"]: [] for c in cells}
    hashes = []
    for c in cells:
        iss = out[c["index"]]
        if c["image"] is None:
            iss.append(issue("EMPTY_CELL", "칸이 비었다"))
            continue
        if c["figures"] > 1:
            iss.append(issue("MULTI_FIGURE", f"한 칸에 그림 {c['figures']}개"))
        if c["touches_cut"]:
            iss.append(issue("TOUCHES_CUT", "그림이 칸 경계에 닿아 잘렸을 수 있다"))
        bb = c["image"].getchannel("A").getbbox()
        size = max(bb[2] - bb[0], bb[3] - bb[1]) if bb else 0
        if size < min_px:
            iss.append(issue("TOO_SMALL", f"그림 크기 {size}px < {min_px}px"))
        h = phash(c["image"])
        for j, other in hashes:
            d = int((h != other).sum())
            if d <= dup_bits:
                iss.append(issue("NEAR_DUPLICATE", f"{j}번 칸과 거의 같다(차이 {d}/255)", "warn"))
                break
        hashes.append((c["index"], h))
    return out


def sheet_verdict(sheet_issues: list, cell_issues: dict) -> str:
    if any(i["level"] == "fail" for i in sheet_issues):
        return "whole"
    fails = [i for v in cell_issues.values() for i in v if i["level"] == "fail"]
    if any(i["code"] in ("EMPTY_CELL", "MULTI_FIGURE") for i in fails):
        return "whole"
    return "cells" if fails else "ok"
