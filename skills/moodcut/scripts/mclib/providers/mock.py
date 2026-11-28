"""비용 0 시험 연결. 참조 그림을 격자에 배치해 가짜 시트를 만든다."""
from __future__ import annotations

import os
from pathlib import Path

from PIL import Image

from .base import Provider, result

CELL, GAP = 512, 96


class MockProvider(Provider):
    name = "mock"
    transparent = True
    billing = "free"

    def __init__(self, cfg, workdir=None):
        super().__init__(cfg, workdir)
        self.done = 0

    def check(self) -> dict:
        return {"ok": True, "detail": "시험 연결(비용 없음)", "guide": ""}

    def _figure(self, ref: Image.Image, i: int, box: int) -> Image.Image:
        im = ref
        if i % 2:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        im = im.rotate(((i % 3) - 1) * 8, resample=Image.BICUBIC, expand=True)
        scale = (0.9 + 0.05 * (i % 3)) * box / max(im.size)
        return im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS)

    def generate(self, prompt, refs, out, layout):
        limit = os.environ.get("MOODCUT_MOCK_FAIL_AFTER")
        if limit is not None and self.done >= int(limit):
            code = os.environ.get("MOODCUT_MOCK_FAIL_CODE", "QUOTA")
            self.done += 1  # 보낸 것은 실패해도 센다
            return result(False, f"mock: {code} (시험용)", code)
        ref = Image.open(refs[0]).convert("RGBA")
        bbox = ref.getchannel("A").getbbox()
        ref = ref.crop(bbox) if bbox else ref
        if not layout:
            canvas = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
            fig = self._figure(ref, 0, int(1024 * 0.75))
            canvas.alpha_composite(fig, ((1024 - fig.width) // 2, (1024 - fig.height) // 2))
        else:
            cols, rows = max(layout), len(layout)
            canvas = Image.new("RGBA", (cols * CELL + (cols + 1) * GAP, rows * CELL + (rows + 1) * GAP), (0, 0, 0, 0))
            i = 0
            for r, k in enumerate(layout):
                for c in range(k):
                    x0 = GAP + (cols - k) * (CELL + GAP) // 2 + c * (CELL + GAP)
                    y0 = GAP + r * (CELL + GAP)
                    fig = self._figure(ref, i, int(CELL * 0.85))
                    canvas.alpha_composite(fig, (x0 + (CELL - fig.width) // 2, y0 + (CELL - fig.height) // 2))
                    i += 1
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        canvas.save(out)
        self.done += 1
        return result(True, seconds=0)
