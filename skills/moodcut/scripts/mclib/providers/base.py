"""연결(provider) 공통 인터페이스."""
from __future__ import annotations

from pathlib import Path


def result(ok: bool, error: str = "", code: str = "", **meta) -> dict:
    return {"ok": ok, "error": error, "code": code, "meta": meta}


class Provider:
    name = ""
    transparent = True
    billing = "free"

    def __init__(self, cfg: dict, workdir: Path | None = None):
        self.cfg = cfg
        self.workdir = Path(workdir) if workdir else None

    def check(self) -> dict:
        raise NotImplementedError

    def generate(self, prompt: str, refs: list, out: Path, layout: list | None) -> dict:
        raise NotImplementedError


def redact(text: str, secrets: list, min_len: int = 8) -> str:
    """키 전체와, 응답이 잘려 남은 앞 조각(min_len자 이상)까지 가린다."""
    out = str(text)
    for s in secrets:
        if not s:
            continue
        out = out.replace(s, "***")
        for n in range(len(s) - 1, min_len - 1, -1):
            out = out.replace(s[:n], "***")
    return out


def read_key(name: str, workdir: Path | None) -> str:
    """환경변수, 없으면 작업 폴더 .env의 KEY=VALUE. 값은 어디에도 출력하지 않는다."""
    import os
    v = os.environ.get(name, "").strip()
    if v or not workdir:
        return v
    env = Path(workdir) / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            k, sep, val = line.partition("=")
            k = k.strip()
            if k.split(None, 1)[:1] == ["export"]:  # `export KEY=값` 도 흔한 형식이다
                k = k.split(None, 1)[1].strip() if " " in k or "\t" in k else ""
            if sep and k == name:
                return val.strip().strip('"').strip("'")
    return ""


BAD_KEY_WORDS = ("api key", "api_key_invalid", "invalid authentication", "unauthenticated")


def http_code(status: int, body: str = "") -> str:
    if status in (401, 403):
        return "AUTH"
    if status == 429:
        return "QUOTA"
    if status == 400 and any(w in body.lower() for w in BAD_KEY_WORDS):
        return "AUTH"  # Gemini는 키가 잘못돼도 400을 준다. 계속 보내면 요청만 버린다
    return "HTTP"


def key_guide(var: str, service: str) -> str:
    return (f"{service} 크레딧 연결에 쓸 API 키가 없습니다.\n"
            f"- 환경변수 {var}에 키를 넣거나, 작업 폴더의 .env 파일에 `{var}=<키>` 한 줄을 적습니다.\n"
            "- .env는 공개 저장소에 올리지 마세요.\n"
            "크레딧 연결은 요청 한 번마다 요금이 나갑니다. 요금은 각 서비스의 요금표를 따릅니다.")
