"""통과한 감정 PNG를 한 장에 모은 확인용 미리보기. 결과물이 아니라 눈 판정용이다."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

THUMB, LABEL, COLS = 256, 28, 4


def build(items: list, out: Path) -> Path:
    """items = [(감정 id, PNG 경로)]."""
    cols = max(1, min(COLS, len(items)))
    rows = max(1, -(-len(items) // cols))
    sheet = Image.new("RGB", (cols * THUMB, rows * (THUMB + LABEL)), (238, 238, 238))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    for i, (eid, path) in enumerate(items):
        x, y = (i % cols) * THUMB, (i // cols) * (THUMB + LABEL)
        with Image.open(path) as im:
            im = im.convert("RGBA")
            im.thumbnail((THUMB - 16, THUMB - 16))
            tile = Image.new("RGBA", (THUMB, THUMB), (238, 238, 238, 255))
            tile.alpha_composite(im, ((THUMB - im.width) // 2, (THUMB - im.height) // 2))
        sheet.paste(tile.convert("RGB"), (x, y))
        draw.text((x + 8, y + THUMB + 6), eid, fill=(40, 40, 40), font=font)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return Path(out)
