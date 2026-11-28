"""작업 폴더의 character.json 읽기 · 빈 칸 찾기 · 검증 · 감정 목록 해석."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from PIL import Image

FILE = "character.json"
REQUIRED = ["name", "reference", "features", "connection"]
DEFAULTS = {
    "never": [],
    "style": "Keep the exact drawing style of the reference image.",
    "emotions": "basic-9",
    "grid": "3x3",
    "framing": "varied",
    "outline": False,
    "fill_enclosed": False,
    "credit": {"openai_model": "gpt-image-1", "gemini_model": None},
}
CONNECTIONS = ("subscription", "openai", "gemini", "mock")
GRID_NAMES = ("2x2", "3x3", "4x3")
FRAMINGS = ("varied", "uniform")
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]*")


def _empty(v) -> bool:
    return v is None or v == "" or v == [] or v == {}


def blank() -> dict:
    cfg = {k: None for k in REQUIRED}
    cfg.update(copy.deepcopy(DEFAULTS))
    return cfg


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load(workdir: Path) -> dict:
    path = Path(workdir) / FILE
    if not path.exists():
        raise FileNotFoundError(str(path))
    return _merge(blank(), json.loads(path.read_text(encoding="utf-8")))


def save(workdir: Path, cfg: dict) -> None:
    path = Path(workdir) / FILE
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def missing(cfg: dict) -> list:
    out = [k for k in REQUIRED if _empty(cfg.get(k))]
    if cfg.get("connection") == "gemini" and _empty((cfg.get("credit") or {}).get("gemini_model")):
        out.append("credit.gemini_model")
    return out


def _load_preset(name: str, presets_dir: Path) -> list:
    path = Path(presets_dir) / f"{name}.json"
    if not path.exists():
        raise KeyError(name)
    data = json.loads(path.read_text(encoding="utf-8"))
    base = _load_preset(data["extends"], presets_dir) if data.get("extends") else []
    return base + data["emotions"]


def resolve_emotions(cfg: dict, presets_dir: Path) -> tuple:
    """감정 목록과, 단서(face · pose)가 빈 감정 id 목록을 돌려준다."""
    src = cfg.get("emotions")
    items = _load_preset(src, presets_dir) if isinstance(src, str) else list(src or [])
    emotions, need = [], []
    for it in items:
        it = it if isinstance(it, dict) else {}
        e = {"id": str(it.get("id", "")), "name": str(it.get("name", "")),
             "face": str(it.get("face") or ""), "pose": str(it.get("pose") or ""),
             "framing": str(it.get("framing") or "")}
        emotions.append(e)
        if not e["face"] or not e["pose"]:
            need.append(e["id"])
    return emotions, need


def reference_path(cfg: dict, workdir: Path) -> Path:
    p = Path(str(cfg.get("reference")))
    return p if p.is_absolute() else Path(workdir) / p


def reference_is_opaque(path: Path) -> bool:
    with Image.open(path) as im:
        if im.mode not in ("RGBA", "LA", "PA") and "transparency" not in im.info:
            return True
        return im.convert("RGBA").getchannel("A").getextrema()[0] >= 250


def validate(cfg: dict, workdir: Path, presets_dir: Path) -> dict:
    errors, warnings = [], []
    if cfg.get("grid") not in GRID_NAMES:
        errors.append(f"grid: {cfg.get('grid')!r}는 쓸 수 없다. {', '.join(GRID_NAMES)} 중 하나")
    if cfg.get("framing") not in FRAMINGS:
        errors.append(f"framing: {cfg.get('framing')!r}는 쓸 수 없다. {', '.join(FRAMINGS)} 중 하나")
    conn = cfg.get("connection")
    if conn is not None and conn not in CONNECTIONS:
        errors.append(f"connection: {conn!r}는 없는 연결이다. {', '.join(CONNECTIONS)} 중 하나")
    if not _empty(cfg.get("reference")):
        ref = reference_path(cfg, workdir)
        if not ref.exists():
            errors.append(f"reference: 파일이 없다 ({ref})")
        else:
            try:
                if reference_is_opaque(ref):
                    warnings.append("REF_OPAQUE: 참조 그림에 투명 배경이 없다. 프롬프트에 캐릭터만 그리라는 줄을 덧붙인다")
            except OSError as e:
                errors.append(f"reference: 그림으로 열 수 없다 ({type(e).__name__})")
    for key in ("features", "never"):
        if cfg.get(key) is not None and not isinstance(cfg.get(key), list):
            errors.append(f"{key}: 문장 목록이어야 한다. 한 개뿐이어도 대괄호로 감싼다")
    src = cfg.get("emotions")
    if isinstance(src, list) and any(not isinstance(it, dict) for it in src):
        errors.append("emotions: 항목마다 id · name을 가진 객체여야 한다")
        src = None
    try:
        emotions, _ = resolve_emotions(cfg, presets_dir) if src is not None else ([], [])
    except KeyError as e:
        errors.append(f"emotions: 프리셋 {e.args[0]!r}가 없다")
        emotions = []
    seen = set()
    for e in emotions:
        if not ID_RE.fullmatch(e["id"]):
            errors.append(f"emotions: id {e['id']!r}는 영문 소문자 · 숫자 · 하이픈만 쓴다")
        elif e["id"] in seen:
            errors.append(f"emotions: id {e['id']!r}가 두 번 나온다")
        seen.add(e["id"])
        if not e["name"]:
            errors.append(f"emotions: id {e['id']!r}에 name이 없다")
    if not emotions and not any(x.startswith("emotions") for x in errors):
        errors.append("emotions: 감정이 하나도 없다")
    return {"errors": errors, "warnings": warnings}
