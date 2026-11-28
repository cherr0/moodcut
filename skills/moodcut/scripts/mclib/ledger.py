"""작업 기록(log.jsonl). 한 줄에 사건 하나, id마다 마지막 줄이 이긴다."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

FILE = "log.jsonl"


def append(workdir: Path, kind: str, id: str, status: str, **extra) -> None:
    row = {"ts": datetime.now().isoformat(timespec="seconds"), "kind": kind, "id": id, "status": status, **extra}
    with open(Path(workdir) / FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def rows(workdir: Path) -> list:
    path = Path(workdir) / FILE
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def latest(workdir: Path, kind: str) -> dict:
    out = {}
    for r in rows(workdir):
        if r.get("kind") == kind:
            out[r["id"]] = r
    return out


def attempts(workdir: Path, emotion_id: str, connection=None) -> int:
    return sum(1 for r in rows(workdir)
               if r.get("kind") == "emotion" and r.get("id") == emotion_id and r.get("status") == "generated"
               and (connection is None or r.get("connection") == connection))
