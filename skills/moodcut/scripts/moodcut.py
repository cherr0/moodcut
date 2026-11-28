#!/usr/bin/env python3
"""moodcut: 캐릭터 감정 표현을 시트 단위로 뽑아 칸별 투명 PNG로 자른다.

사용: python3 moodcut.py <하위 명령> <작업 폴더> [인자]
하위 명령: connect, setup, set, plan, make, split, fail, retry, single, preview, status, cleanup
출력은 JSON 한 개. 종료 코드: 0 성공, 1 검수 실패 있음, 2 설정 빠짐 · 잘못됨,
3 연결 안 됨, 4 승인 없음 · 불일치, 6 한도 · 인증 오류로 멈춤
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SKILL = HERE.parent
PRESETS = SKILL / "presets"
SAMPLE = SKILL / "sample"

from PIL import Image  # noqa: E402

from mclib import checks, config, imaging, ledger, plan, preview, prompt, split  # noqa: E402
from mclib.providers import get_provider
from mclib.providers import subscription  # noqa: E402

MAX_ATTEMPTS = 3  # 첫 생성 + 다시 뽑기 2번


class Exit(Exception):
    def __init__(self, code: int, payload: dict):
        super().__init__(code)
        self.code, self.payload = code, payload


def emit(payload: dict, code: int = 0) -> int:
    print(json.dumps(payload, ensure_ascii=False, indent=1))
    return code


def load_ready(wd: Path) -> tuple:
    try:
        cfg = config.load(wd)
    except FileNotFoundError:
        raise Exit(2, {"error": "character.json이 없다. 먼저 setup을 실행한다"})
    miss = config.missing(cfg)
    if miss:
        raise Exit(2, {"error": "빈 설정이 있다", "missing": miss})
    v = config.validate(cfg, wd, PRESETS)
    if v["errors"]:
        raise Exit(2, {"error": "설정이 잘못되었다", **v})
    emotions, need = config.resolve_emotions(cfg, PRESETS)
    if need:
        raise Exit(2, {"error": "얼굴 · 몸짓 단서가 빈 감정이 있다", "needs_cues": need})
    return cfg, {e["id"]: e for e in emotions}, v["warnings"]


def pending_sheets(wd: Path) -> list:
    out = []
    for sid, row in ledger.latest(wd, "sheet").items():
        if row["status"] == "planned":
            out.append({"id": sid, "layout": row.get("layout"), "emotions": row["emotions"],
                        "single": row.get("single", False), "connection": row.get("connection")})
    return out


def stale_reason(sheet: dict, cfg: dict, emotions: dict) -> str:
    """보내지 않은 계획이 지금 설정과 맞는지. 아직 요청하지 않았으므로 버려도 비용이 없다."""
    if sheet.get("connection") != cfg["connection"]:
        return f"연결이 {sheet.get('connection')}에서 {cfg['connection']}로 바뀌었다"
    if any(eid not in emotions for eid in sheet["emotions"]):
        return "감정 목록이 바뀌었다"
    if not sheet.get("single") and sheet["layout"]:
        want = plan.layout_for(len(sheet["emotions"]), plan.GRIDS[cfg["grid"]][0])
        if list(sheet["layout"]) != want:  # 줄이 덜 찬 다시 뽑기 시트도 여기서 같게 나온다
            return "격자가 바뀌었다"
    return ""


def sync_pending(wd: Path, cfg: dict, emotions: dict) -> list:
    """지금 설정과 맞지 않는 대기 계획을 버리고, 남은 대기 계획을 돌려준다."""
    pend = pending_sheets(wd)
    reasons = {s["id"]: stale_reason(s, cfg, emotions) for s in pend}
    if not any(reasons.values()):
        return pend
    for s in pend:  # 하나라도 어긋나면 전부 다시 나눈다
        ledger.append(wd, "sheet", s["id"], "cancelled", reason=reasons[s["id"]] or "함께 다시 나눔")
    return []


def record_plan(wd: Path, sheets: list, connection: str) -> None:
    for s in sheets:
        ledger.append(wd, "sheet", s["id"], "planned", layout=s["layout"], emotions=s["emotions"],
                      single=s.get("single", False), connection=connection)


def next_index(wd: Path, prefix: str) -> int:
    nums = []
    for sid in ledger.latest(wd, "sheet"):
        if sid.startswith(prefix) and sid[len(prefix):].isdigit():
            nums.append(int(sid[len(prefix):]))
    return max(nums, default=0) + 1


# ---------- 하위 명령 ----------

def cmd_connect(wd: Path, a) -> int:
    try:
        cfg = config.load(wd)
    except FileNotFoundError:
        cfg = config.blank()
    chosen = cfg.get("connection")
    names = [chosen] if chosen in config.CONNECTIONS and not a.all else list(config.CONNECTIONS)
    res = {n: get_provider(n, cfg, wd).check() for n in names}
    code = 3 if chosen in res and not res[chosen]["ok"] else 0
    return emit({"chosen": chosen, "providers": res}, code)


def cmd_setup(wd: Path, a) -> int:
    wd.mkdir(parents=True, exist_ok=True)
    created = False
    if not (wd / config.FILE).exists():
        if a.sample:
            shutil.copy(SAMPLE / "character.json", wd / config.FILE)
            shutil.copy(SAMPLE / "test-character.png", wd / "test-character.png")
        else:
            config.save(wd, config.blank())
        created = True
    cfg = config.load(wd)
    v = config.validate(cfg, wd, PRESETS)
    try:
        need = config.resolve_emotions(cfg, PRESETS)[1]
    except KeyError:
        need = []
    return emit({"created": created, "missing": config.missing(cfg), **v, "needs_cues": need})


def cmd_set(wd: Path, a) -> int:
    try:
        cfg = json.loads((wd / config.FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return emit({"error": "character.json이 없다. 먼저 setup을 실행한다"}, 2)
    try:
        value = json.loads(a.value)
    except json.JSONDecodeError:
        value = a.value
    node = cfg
    keys = a.key.split(".")
    for k in keys[:-1]:
        node = node.setdefault(k, {})
    node[keys[-1]] = value
    config.save(wd, cfg)
    return emit({"set": a.key, "value": value})


def _plan_output(wd: Path, cfg: dict, sheets: list, **extra) -> int:
    return emit({"sheets": sheets, **plan.summary(sheets, cfg["connection"]), **extra})


def touched_here(wd: Path, connection: str) -> set:
    """지금 연결로 이미 다뤄 본 감정. 연결이 바뀌면 그 결과는 세지 않는다."""
    return {r["id"] for r in ledger.rows(wd)
            if r.get("kind") == "emotion" and r.get("connection") == connection}


def cmd_plan(wd: Path, a) -> int:
    cfg, emotions, warnings = load_ready(wd)
    pend = sync_pending(wd, cfg, emotions)
    if pend:
        return _plan_output(wd, cfg, pend, warnings=warnings)
    known = touched_here(wd, cfg["connection"])
    todo = [eid for eid in emotions if eid not in known]
    sheets = plan.make_sheets(todo, cfg["grid"], "s", next_index(wd, "s"))
    record_plan(wd, sheets, cfg["connection"])
    return _plan_output(wd, cfg, sheets, warnings=warnings)


def cmd_retry(wd: Path, a) -> int:
    cfg, emotions, _ = load_ready(wd)
    pend = sync_pending(wd, cfg, emotions)
    if pend:
        return _plan_output(wd, cfg, pend, exhausted=[])
    todo, exhausted = [], []
    for eid, row in ledger.latest(wd, "emotion").items():
        if row["status"] != "failed" or eid not in emotions or row.get("connection") != cfg["connection"]:
            continue
        if ledger.attempts(wd, eid, cfg["connection"]) >= MAX_ATTEMPTS:
            ledger.append(wd, "emotion", eid, "exhausted", connection=cfg["connection"])
            exhausted.append(eid)
        else:
            todo.append(eid)
    rounds = [int(s[1:].split("-")[0]) for s in ledger.latest(wd, "sheet") if s.startswith("r") and "-" in s]
    prefix = f"r{max(rounds, default=0) + 1}-"
    sheets = plan.make_sheets(todo, cfg["grid"], prefix)
    record_plan(wd, sheets, cfg["connection"])
    return _plan_output(wd, cfg, sheets, exhausted=exhausted)


def _retire(wd: Path, eid: str, tag: str) -> None:
    """떨어진 감정의 옛 결과를 review/rejected로 옮긴다. out/에는 통과한 것만 남는다."""
    rej = wd / "review" / "rejected"
    for folder in ("out", "outlined"):
        f = wd / folder / f"{eid}.png"
        if f.exists():
            rej.mkdir(parents=True, exist_ok=True)
            dest = rej / f"{eid}-{folder}-{tag}.png"
            n = 2
            while dest.exists():  # 거절 보관함은 안전망이다. 덮어쓰면 증거가 사라진다
                dest = rej / f"{eid}-{folder}-{tag}-{n}.png"
                n += 1
            shutil.move(str(f), str(dest))


def _save_cell(wd: Path, cfg: dict, eid: str, img) -> None:
    if cfg.get("fill_enclosed"):
        img = imaging.fill_enclosed(img)
    (wd / "out").mkdir(exist_ok=True)
    img.save(wd / "out" / f"{eid}.png")
    if cfg.get("outline"):
        (wd / "outlined").mkdir(exist_ok=True)
        imaging.add_outline(img).save(wd / "outlined" / f"{eid}.png")


def run_sheets(wd: Path, cfg: dict, emotions: dict, sheets: list) -> int:
    conn = cfg["connection"]
    provider = get_provider(conn, cfg, wd)
    chk = provider.check()
    if not chk["ok"]:
        return emit({"error": "연결이 안 되어 있다", "connection": conn, **chk}, 3)
    ref = config.reference_path(cfg, wd)
    ref_opaque = config.reference_is_opaque(ref)
    bg = None if provider.transparent else imaging.pick_bg_color(Image.open(ref))
    bg_hex = "#%02X%02X%02X" % bg if bg else None
    report = {"sheets": [], "passed": [], "failed": {}, "warnings": {}, "skipped": []}
    for n, s in enumerate(sheets):
        single = s.get("single")
        if single:
            text = prompt.single_prompt(cfg, emotions[s["emotions"][0]], provider.transparent, bg_hex, ref_opaque)
        else:
            text = prompt.sheet_prompt(cfg, s, emotions, provider.transparent, bg_hex, ref_opaque)
        out = wd / "sheets" / f"{s['id']}.png"
        (wd / "sheets").mkdir(exist_ok=True)
        (wd / "sheets" / f"{s['id']}.prompt.txt").write_text(text, encoding="utf-8")
        try:
            r = provider.generate(text, [ref], out, None if single else s["layout"])
        except Exception as e:  # noqa: BLE001  요청은 이미 나갔으니 기록하고 넘어간다
            r = {"ok": False, "error": f"{type(e).__name__}: {e}", "code": "ERROR", "meta": {}}
        if not r["ok"]:
            if r["code"] in ("QUOTA", "AUTH"):
                if r["meta"].get("thread_id"):  # 시트 상태는 planned 그대로 두고 id만 남긴다
                    ledger.append(wd, "thread", r["meta"]["thread_id"], "seen", sheet=s["id"])
                report.update(error=r["error"], code=r["code"], stopped=s["id"], remaining=len(sheets) - n)
                return emit(report, 6)
            ledger.append(wd, "sheet", s["id"], "failed", error=r["error"], code=r["code"], **r["meta"])
            for eid in s["emotions"]:
                ledger.append(wd, "emotion", eid, "failed", sheet=s["id"], reasons=[r["code"]], connection=conn)
                report["failed"][eid] = [r["code"]]
            report["sheets"].append({"id": s["id"], "verdict": "error", "error": r["error"]})
            continue
        ledger.append(wd, "sheet", s["id"], "generated", transparent=provider.transparent,
                      bg=list(bg) if bg else None, **r["meta"])
        for eid in s["emotions"]:
            ledger.append(wd, "emotion", eid, "generated", sheet=s["id"], connection=conn)
        cut_sheet(wd, cfg, s, out, report, transparent=provider.transparent, bg=bg)
    return emit(report, 1 if report["failed"] else 0)


def cut_sheet(wd: Path, cfg: dict, s: dict, path: Path, report: dict,
              transparent: bool = True, bg=None, min_px=None, respect_prior: bool = False) -> str:
    """받은 시트를 잘라 검수하고 통과한 칸을 저장한다. 이미지 요청을 보내지 않는다.
    respect_prior면 사람이 떨어뜨린 감정과 다른 시트의 더 새 결과를 건드리지 않는다."""
    conn = s.get("connection") or cfg["connection"]
    img = Image.open(path)
    if not transparent and not imaging.has_alpha(img):
        wanted = tuple(bg) if bg else (0, 255, 0)
        img = imaging.chroma_to_alpha(img, imaging.detect_bg_color(img, wanted, near=None if not bg else 110))
    layout = [1] if s.get("single") else s["layout"]
    sheet_issues = checks.check_sheet(img, expected=None if s.get("single") else sum(layout))
    cells = split.split_sheet(img, layout)
    limit = min_px if min_px is not None else checks.min_content_px(img.width, img.height, layout)
    cell_issues = checks.check_cells(cells, min_px=limit)
    verdict = checks.sheet_verdict(sheet_issues, cell_issues)
    ledger.append(wd, "sheet", s["id"], "split", verdict=verdict)
    report["sheets"].append({"id": s["id"], "verdict": verdict, "issues": sheet_issues})
    prior = ledger.latest(wd, "emotion") if respect_prior else {}
    for cell, eid in zip(cells, s["emotions"]):
        was = prior.get(eid, {})
        if was.get("status") == "failed" and "VISUAL" in (was.get("reasons") or []):
            report.setdefault("skipped", []).append({"emotion": eid, "reason": "사람이 떨어뜨린 감정이다"})
            continue
        if was.get("status") == "passed" and was.get("sheet") not in (None, s["id"]):
            report.setdefault("skipped", []).append(
                {"emotion": eid, "reason": f"다른 시트({was['sheet']})의 통과 결과가 더 새것이다"})
            continue
        iss = cell_issues[cell["index"]]
        fails = [i["code"] for i in iss if i["level"] == "fail"]
        warns = [i["detail"] for i in iss if i["level"] == "warn"]
        if verdict == "whole":
            fails = fails + [i["code"] for i in sheet_issues] or ["SHEET_FAILED"]
        if fails:
            ledger.append(wd, "emotion", eid, "failed", sheet=s["id"], reasons=fails, connection=conn)
            _retire(wd, eid, f"{s['id']}-{ledger.attempts(wd, eid)}")
            report["failed"][eid] = fails
            continue
        _save_cell(wd, cfg, eid, cell["image"])
        ledger.append(wd, "emotion", eid, "passed", sheet=s["id"], warnings=warns, connection=conn)
        report["passed"].append(eid)
        if warns:
            report["warnings"][eid] = warns
    return verdict


def _approve(a, expected: int) -> None:
    if a.approve != expected:
        raise Exit(4, {"error": f"--approve {a.approve}가 보낼 요청 수와 다르다", "requests": expected})


def cmd_make(wd: Path, a) -> int:
    cfg, emotions, _ = load_ready(wd)
    sheets = pending_sheets(wd)
    if not sheets:
        return emit({"requests": 0, "message": "보낼 시트가 없다. plan 또는 retry를 먼저 실행한다"})
    changed = [(s["id"], stale_reason(s, cfg, emotions)) for s in sheets if stale_reason(s, cfg, emotions)]
    if changed:  # 승인은 그때 보여 준 연결 · 요청 수에만 걸린다
        raise Exit(4, {"error": "설정이 바뀌어 승인이 더 이상 맞지 않는다. plan을 다시 실행해 승인받는다",
                       "connection": cfg["connection"], "changed": [{"sheet": i, "reason": r} for i, r in changed]})
    _approve(a, len(sheets))
    return run_sheets(wd, cfg, emotions, sheets)


def cmd_single(wd: Path, a) -> int:
    cfg, emotions, _ = load_ready(wd)
    if a.emotion not in emotions:
        return emit({"error": f"감정 id {a.emotion!r}가 설정에 없다"}, 2)
    _approve(a, 1)
    chk = get_provider(cfg["connection"], cfg, wd).check()
    if not chk["ok"]:  # 연결이 안 되면 계획을 남기지 않는다. 남으면 다음 plan이 이것만 보여 준다
        return emit({"error": "연결이 안 되어 있다", "connection": cfg["connection"], **chk}, 3)
    sid = f"one-{a.emotion}-{next_index(wd, f'one-{a.emotion}-')}"
    sheet = {"id": sid, "layout": None, "emotions": [a.emotion], "single": True}
    record_plan(wd, [sheet], cfg["connection"])
    return run_sheets(wd, cfg, emotions, [sheet])


def sheet_info(wd: Path) -> dict:
    """시트별 정보. layout과 emotions는 planned 줄에만 있으므로 모든 줄에서 모은다."""
    out = {}
    for r in ledger.rows(wd):
        if r.get("kind") != "sheet":
            continue
        info = out.setdefault(r["id"], {"id": r["id"], "layout": None, "emotions": [], "single": False,
                                        "connection": None, "transparent": None, "bg": None})
        info["status"] = r.get("status")
        for k in ("layout", "emotions", "single", "connection", "transparent", "bg"):
            if r.get(k) is not None:
                info[k] = r[k]
    return out


def cmd_split(wd: Path, a) -> int:
    """이미 받은 시트를 다시 자른다. 검수 기준을 바꿨거나 칸이 어긋났을 때 쓴다. 비용 없음."""
    cfg, emotions, _ = load_ready(wd)
    rows = sheet_info(wd)
    want = set(a.sheet or [])
    report = {"sheets": [], "passed": [], "failed": {}, "warnings": {}, "skipped": []}
    for sid in sorted(want - set(rows)):
        report["skipped"].append({"sheet": sid, "reason": "기록에 없는 시트 id"})
    for sid, row in rows.items():
        if want and sid not in want:
            continue
        path = wd / "sheets" / f"{sid}.png"
        if not path.exists() or (not row.get("layout") and not row.get("single")):
            if want:
                report["skipped"].append({"sheet": sid, "reason": "받아 둔 시트 파일이 없다"})
            continue
        if row.get("connection") and row["connection"] != cfg["connection"]:
            report["skipped"].append(
                {"sheet": sid, "reason": f"다른 연결({row['connection']})로 받은 시트다"})
            continue
        if any(eid not in emotions for eid in row["emotions"]):
            report["skipped"].append({"sheet": sid, "reason": "감정 목록이 바뀌어 칸과 이름을 맞출 수 없다"})
            continue
        # 기록이 없는 옛 작업 폴더는 파일을 보고 판단한다
        transparent = row["transparent"] if row["transparent"] is not None \
            else imaging.has_alpha(Image.open(path))
        # 무슨 색을 시켰는지 기록에 없으면 테두리에서 읽은 색을 그대로 믿는다
        bg = tuple(row["bg"]) if row.get("bg") else None
        cut_sheet(wd, cfg, row, path, report, transparent=transparent, bg=bg,
                  min_px=a.min_px, respect_prior=True)
    sheet_skips = [x for x in report["skipped"] if "sheet" in x]
    return emit(report, 1 if report["failed"] or sheet_skips else 0)


VALID_THREAD = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{3,}$")  # glob 문자를 막는다


def cmd_cleanup(wd: Path, a) -> int:
    """이 작업 폴더가 만든 Codex 스레드의 세션 기록만 지운다. 기본은 목록만 보여 준다."""
    home = subscription.codex_home()
    seen = {str(r["thread_id"]) for r in ledger.rows(wd) if r.get("thread_id")}
    ids = sorted(t for t in seen if VALID_THREAD.match(t))
    odd = sorted(seen - set(ids))  # glob 문자가 섞인 id로 남의 파일을 지우지 않는다
    root = (home / "sessions").resolve()
    targets = []
    for tid in ids:
        if root.is_dir():
            targets += [p for p in root.rglob(f"*{tid}*")
                        if p.is_file() and root in p.resolve().parents]
        d = home / "generated_images" / tid
        if d.is_dir() and not any(d.iterdir()):
            targets.append(d)
    out = {"threads": ids, "skipped_threads": odd, "codex_home": str(home),
           "bytes": sum(p.stat().st_size for p in targets if p.is_file())}
    if not a.yes:
        return emit({**out, "deleted": [], "would_delete": [str(p) for p in targets]})
    deleted, failed = [], []
    for p in targets:
        try:
            p.rmdir() if p.is_dir() else p.unlink()
            deleted.append(str(p))
        except OSError as e:
            failed.append({"path": str(p), "error": f"{type(e).__name__}: {e}"})
    return emit({**out, "deleted": deleted, "failed": failed, "would_delete": []})


def cmd_fail(wd: Path, a) -> int:
    try:
        conn = config.load(wd).get("connection")
    except FileNotFoundError:
        conn = None
    known = ledger.latest(wd, "emotion")
    unknown = [e for e in a.ids if e not in known]
    if unknown:
        return emit({"error": "기록에 없는 감정 id", "unknown": unknown}, 2)
    for eid in a.ids:
        ledger.append(wd, "emotion", eid, "failed", reasons=["VISUAL"], note=a.note or "", connection=conn)
        _retire(wd, eid, f"visual-{ledger.attempts(wd, eid)}")
    return emit({"failed": a.ids})


def cmd_preview(wd: Path, a) -> int:
    items = [(eid, wd / "out" / f"{eid}.png") for eid, row in ledger.latest(wd, "emotion").items()
             if row["status"] == "passed" and (wd / "out" / f"{eid}.png").exists()]
    if not items:
        return emit({"count": 0, "path": None, "message": "통과한 감정이 아직 없다"})
    path = preview.build(items, wd / "review" / "preview.png")
    return emit({"path": str(path.relative_to(wd)), "count": len(items)})


def cmd_status(wd: Path, a) -> int:
    em = {k: v["status"] for k, v in ledger.latest(wd, "emotion").items()}
    sh = {k: v["status"] for k, v in ledger.latest(wd, "sheet").items()}
    # 실패한 요청도 한도 · 요금을 쓴다. 보낸 것은 모두 센다
    used = sum(1 for r in ledger.rows(wd)
               if r.get("kind") == "sheet" and r.get("status") in ("generated", "failed"))
    return emit({"emotions": em, "sheets": sh, "requests_used": used})


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="moodcut", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("workdir")
        sp.set_defaults(fn=fn)
        return sp

    add("connect", cmd_connect, "연결 상태").add_argument("--all", action="store_true", help="모든 연결을 확인")
    add("setup", cmd_setup, "작업 폴더 만들기, 빈 칸 보고").add_argument("--sample", action="store_true", help="테스트 캐릭터로 채우기")
    sp = add("set", cmd_set, "설정 한 칸 바꾸기(값은 JSON)")
    sp.add_argument("key")
    sp.add_argument("value")
    add("plan", cmd_plan, "시트 나누기와 요청 수")
    add("make", cmd_make, "승인된 시트 생성 · 자르기 · 검수").add_argument("--approve", type=int, required=True)
    sp = add("fail", cmd_fail, "눈 판정 실패 기록")
    sp.add_argument("ids", nargs="+")
    sp.add_argument("--note", default="")
    add("retry", cmd_retry, "실패한 감정 다시 뽑기 계획")
    sp = add("split", cmd_split, "받아 둔 시트를 다시 자른다(요청 없음)")
    sp.add_argument("--sheet", action="append", help="시트 id. 여러 번 쓸 수 있다")
    sp.add_argument("--min-px", type=int, default=None, help="칸 최소 크기를 직접 정한다")
    add("cleanup", cmd_cleanup, "이 폴더가 만든 Codex 세션 기록 정리").add_argument(
        "--yes", action="store_true", help="실제로 지운다. 없으면 목록만 보여 준다")
    sp = add("single", cmd_single, "감정 하나를 단독 요청으로")
    sp.add_argument("emotion")
    sp.add_argument("--approve", type=int, required=True)
    add("preview", cmd_preview, "통과한 감정 모음 미리보기")
    add("status", cmd_status, "감정 · 시트 상태")
    return p


def main(argv=None) -> int:
    a = parser().parse_args(argv)
    try:
        return a.fn(Path(a.workdir).expanduser().resolve(), a)
    except Exit as e:
        return emit(e.payload, e.code)
    except Exception as e:  # noqa: BLE001  에이전트가 읽을 수 있게 JSON으로 낸다
        import traceback
        return emit({"error": f"처리하지 못한 오류: {type(e).__name__}: {e}",
                     "traceback": traceback.format_exc()[-1500:]}, 5)


if __name__ == "__main__":
    sys.exit(main())
