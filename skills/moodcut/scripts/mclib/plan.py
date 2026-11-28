"""감정 목록을 시트로 나눈다. 빈 칸은 두지 않고 마지막 줄만 적게 둔다."""
from __future__ import annotations

GRIDS = {"2x2": (2, 2), "3x3": (3, 3), "4x3": (4, 3)}  # (열, 줄)
BILLING = {"subscription": "quota", "openai": "credit", "gemini": "credit", "mock": "free"}


def layout_for(n: int, cols: int) -> list:
    full, rest = divmod(n, cols)
    return [cols] * full + ([rest] if rest else [])


def make_sheets(emotion_ids: list, grid: str, prefix: str = "s", start: int = 1) -> list:
    cols, rows = GRIDS[grid]
    cap = cols * rows
    sheets = []
    for k, first in enumerate(range(0, len(emotion_ids), cap), start):
        chunk = list(emotion_ids[first:first + cap])
        sheets.append({"id": f"{prefix}{k:02d}", "layout": layout_for(len(chunk), cols), "emotions": chunk})
    return sheets


def summary(sheets: list, connection: str) -> dict:
    return {"requests": len(sheets), "connection": connection, "billing": BILLING.get(connection, "credit")}
