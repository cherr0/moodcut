"""OpenAI 크레딧 연결(Images API 편집 엔드포인트, 참조 그림 첨부). 실제 호출 시험 안 함."""
from __future__ import annotations

import base64
import json
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .. import imaging
from .base import Provider, http_code, key_guide, read_key, redact, result

URL = "https://api.openai.com/v1/images/edits"
KEY = "OPENAI_API_KEY"


def size_for(layout) -> str:
    if not layout:
        return "1024x1024"
    cols, rows = max(layout), len(layout)
    return "1536x1024" if cols > rows else ("1024x1536" if rows > cols else "1024x1024")


def build_request(prompt: str, ref: Path, model: str, size: str, transparent: bool, key: str) -> Request:
    boundary = uuid.uuid4().hex
    fields = {"model": model, "prompt": prompt, "size": size, "n": "1"}
    if transparent:
        fields["background"] = "transparent"
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    # 원본이 JPG여도 실제 PNG로 바꿔 보낸다. 큰 그림은 줄인다
    parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="reference.png"\r\n'
                  "Content-Type: image/png\r\n\r\n").encode() + imaging.reference_bytes(ref) + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return Request(URL, data=b"".join(parts), method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": f"multipart/form-data; boundary={boundary}"})


class OpenAIProvider(Provider):
    name = "openai"
    billing = "credit"

    def __init__(self, cfg, workdir=None):
        super().__init__(cfg, workdir)
        self.model = (cfg.get("credit") or {}).get("openai_model") or "gpt-image-1"
        self.transparent = self.model.startswith("gpt-image-1")

    def check(self) -> dict:
        if read_key(KEY, self.workdir):
            return {"ok": True, "detail": f"키 있음(값은 표시 안 함), 모델 {self.model}", "guide": ""}
        return {"ok": False, "detail": "API 키 없음", "guide": key_guide(KEY, "OpenAI")}

    def generate(self, prompt, refs, out, layout):
        key = read_key(KEY, self.workdir)
        if not key:
            return result(False, "API 키 없음", "AUTH")
        req = build_request(prompt, refs[0], self.model, size_for(layout), self.transparent, key)
        try:
            with urlopen(req, timeout=int(self.cfg.get("timeout", 300))) as resp:
                data = json.loads(resp.read())
            png = base64.b64decode(data["data"][0]["b64_json"])
        except HTTPError as e:
            raw = e.read().decode("utf-8", "replace") if e.fp else ""
            body = redact(raw, [key])[:300]  # 가린 뒤에 자른다. 먼저 자르면 키 앞부분이 남는다
            return result(False, f"HTTP {e.code}: {body}", http_code(e.code, raw))
        except (URLError, OSError, KeyError, IndexError, ValueError, TypeError) as e:
            return result(False, redact(f"{type(e).__name__}: {e}", [key]), "HTTP")
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(png)
        return result(True, model=self.model)
