"""GPT 구독 연결. Codex CLI(ChatGPT 로그인)의 내장 이미지 도구를 부른다."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from .base import Provider, result

STRIP_ENV = ("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID",
             "CODEX_ACCESS_TOKEN", "CODEX_API_KEY")
GUIDE = (
    "GPT 구독 연결이 안 되어 있습니다.\n"
    "1) Codex CLI 설치: https://developers.openai.com/codex/cli 안내를 따릅니다.\n"
    "2) 터미널에서 `codex login`을 실행하고 'Sign in with ChatGPT'로 로그인합니다.\n"
    "3) `codex login status`에 ChatGPT가 보이면 다시 시도합니다.\n"
    "ChatGPT 무료 플랜은 이미지 생성을 쓸 수 없습니다. 생성 횟수는 계정의 이미지 한도에서 차감됩니다."
)
QUOTA_WORDS = ("429", "rate limit", "rate_limit", "usage limit", "limit reached", "quota",
               "too many requests")
AUTH_WORDS = ("401", "403", "unauthorized", "forbidden", "not logged", "login")


def child_env(env: dict) -> dict:
    return {k: v for k, v in env.items() if k not in STRIP_ENV}


def build_cmd(refs: list) -> list:
    cmd = ["codex", "exec", "--json", "--skip-git-repo-check", "--ignore-user-config",
           "-c", 'model_reasoning_effort="low"']
    for r in refs:
        cmd += ["-i", str(r)]
    # `--`가 없으면 -i가 값을 여러 개 받으므로 뒤의 `-`를 두 번째 그림 경로로 먹는다
    return cmd + ["--", "-"]


def instruction(prompt: str) -> str:
    return ("Use the built-in image generation tool to create exactly one image.\n"
            "Pass the prompt below to the tool verbatim. Do not rewrite, shorten, translate or add to it.\n"
            "The background must be real alpha transparency, not a drawn checkerboard or a white fill. "
            "If the tool offers a transparency option, turn it on.\n"
            "Use the attached image as the reference image.\n"
            "After the image is generated, do not run shell commands and do not move files. End your turn.\n"
            "=== PROMPT ===\n" + prompt)


def _code_for(text: str) -> str:
    t = text.lower()
    if any(w in t for w in QUOTA_WORDS):
        return "QUOTA"
    if any(w in t for w in AUTH_WORDS):
        return "AUTH"
    return "NO_IMAGE"


def parse_events(lines: list) -> dict:
    tid, err = "", ""
    for line in lines:
        try:
            e = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(e, dict):
            continue
        if e.get("type") == "thread.started":
            tid = e.get("thread_id") or tid
        elif e.get("type") in ("error", "turn.failed"):
            inner = e.get("error")
            msg = inner.get("message") if isinstance(inner, dict) else (inner or e.get("message"))
            err = str(msg or json.dumps(e, ensure_ascii=False))[:300]
    return {"thread_id": tid, "error": err, "code": _code_for(err) if err else ""}


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def collect(thread_id: str, out: Path, home: Path | None = None) -> bool:
    if not thread_id:
        return False
    d = Path(home or codex_home()) / "generated_images" / thread_id
    pngs = sorted(d.glob("*.png"), key=lambda p: p.stat().st_mtime) if d.is_dir() else []
    if not pngs:
        return False
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(pngs[-1]), str(out))
    return True


def logged_in_with_chatgpt(text: str) -> bool:
    return "chatgpt" in text.lower() and "not logged" not in text.lower()


class SubscriptionProvider(Provider):
    name = "subscription"
    transparent = True
    billing = "quota"

    def check(self) -> dict:
        if not shutil.which("codex"):
            return {"ok": False, "detail": "codex 명령을 찾을 수 없다", "guide": GUIDE}
        try:
            p = subprocess.run(["codex", "login", "status"], capture_output=True, text=True, timeout=30,
                               env=child_env(dict(os.environ)))
        except (OSError, subprocess.TimeoutExpired) as e:
            return {"ok": False, "detail": f"codex login status 실패({type(e).__name__})", "guide": GUIDE}
        if logged_in_with_chatgpt(p.stdout + p.stderr):
            return {"ok": True, "detail": "Codex CLI, ChatGPT 로그인", "guide": ""}
        return {"ok": False, "detail": "ChatGPT로 로그인되어 있지 않다", "guide": GUIDE}

    def generate(self, prompt, refs, out, layout):
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        log = out.with_suffix(".codex.jsonl")
        timeout = int(self.cfg.get("timeout", 600))
        t0 = time.time()
        try:
            p = subprocess.run(build_cmd(refs), input=instruction(prompt), capture_output=True, text=True,
                               encoding="utf-8", timeout=timeout, cwd=str(out.parent),
                               env=child_env(dict(os.environ)))
            stdout = p.stdout
        except subprocess.TimeoutExpired as e:
            stdout = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
            log.write_text(stdout, encoding="utf-8")
            ev = parse_events(stdout.splitlines())
            if collect(ev["thread_id"], out):  # 이미 만들어진 그림은 한도를 썼으니 버리지 않는다
                return result(True, thread_id=ev["thread_id"], seconds=timeout, note="시간 초과 뒤 회수")
            return result(False, f"{timeout}초 안에 끝나지 않았다", "TIMEOUT", thread_id=ev["thread_id"])
        log.write_text(stdout, encoding="utf-8")
        ev = parse_events(stdout.splitlines())
        ok = collect(ev["thread_id"], out)
        if not ok and ev["thread_id"]:
            time.sleep(3)
            ok = collect(ev["thread_id"], out)
        seconds = round(time.time() - t0)
        if ok:
            return result(True, thread_id=ev["thread_id"], seconds=seconds)
        err = ev["error"] or (p.stderr or "")[-300:] or "이미지가 만들어지지 않았다"
        return result(False, err, ev["code"] or _code_for(err), thread_id=ev["thread_id"], seconds=seconds)
