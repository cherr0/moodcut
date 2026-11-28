"""Gemini 크레딧 연결(generateContent, 참조 그림 첨부). 투명 배경 없음 → 단색 배경 후 빼기. 실제 호출 시험 안 함."""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image

from .base import Provider, http_code, key_guide, read_key, redact, result

KEY = "GEMINI_API_KEY"


def _png_b64(path: Path) -> str:
    buf = io.BytesIO()
    with Image.open(path) as im:
        im.convert("RGBA").save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def build_request(prompt: str, ref: Path, model: str, key: str) -> Request:
    body = {"contents": [{"parts": [{"text": prompt},
                                    {"inline_data": {"mime_type": "image/png", "data": _png_b64(ref)}}]}],
            "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    return Request(url, data=json.dumps(body).encode(), method="POST",
                   headers={"x-goog-api-key": key, "Content-Type": "application/json"})


def _image_part(data: dict) -> bytes:
    for part in data["candidates"][0]["content"]["parts"]:
        inline = part.get("inline_data") or part.get("inlineData")
        if inline and inline.get("data"):
            return base64.b64decode(inline["data"])
    raise KeyError("응답에 이미지가 없다")


class GeminiProvider(Provider):
    name = "gemini"
    transparent = False
    billing = "credit"

    def __init__(self, cfg, workdir=None):
        super().__init__(cfg, workdir)
        self.model = (cfg.get("credit") or {}).get("gemini_model") or ""

    def check(self) -> dict:
        if not read_key(KEY, self.workdir):
            return {"ok": False, "detail": "API 키 없음", "guide": key_guide(KEY, "Gemini")}
        if not self.model:
            return {"ok": False, "detail": "모델 이름 없음",
                    "guide": "character.json의 credit.gemini_model에 이미지 생성을 지원하는 Gemini 모델 이름을 적습니다."}
        return {"ok": True, "detail": f"키 있음(값은 표시 안 함), 모델 {self.model}", "guide": ""}

    def generate(self, prompt, refs, out, layout):
        key = read_key(KEY, self.workdir)
        if not key:
            return result(False, "API 키 없음", "AUTH")
        try:
            with urlopen(build_request(prompt, refs[0], self.model, key), timeout=int(self.cfg.get("timeout", 300))) as resp:
                png = _image_part(json.loads(resp.read()))
        except HTTPError as e:
            raw = e.read().decode("utf-8", "replace") if e.fp else ""
            body = redact(raw, [key])[:300]  # 가린 뒤에 자른다. 먼저 자르면 키 앞부분이 남는다
            return result(False, f"HTTP {e.code}: {body}", http_code(e.code, raw))
        except (URLError, OSError, KeyError, IndexError, ValueError, TypeError) as e:
            return result(False, redact(f"{type(e).__name__}: {e}", [key]), "HTTP")
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(png)
        return result(True, model=self.model)
