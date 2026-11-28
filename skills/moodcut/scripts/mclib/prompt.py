"""이미지 요청 프롬프트 조립. 캐릭터 문구는 설정에서만 온다."""
from __future__ import annotations


def _character_block(cfg: dict) -> str:
    lines = [f"Character: {cfg['name']}. Every drawing is the same character, with the design below. "
             "Shapes and colors never change, but they are drawn as that drawing's camera angle shows them, "
             "so a feature may be foreshortened, partly hidden or out of the frame."]
    lines += [f"{i}) {f}" for i, f in enumerate(cfg.get("features") or [], 1)]
    never = list(cfg.get("never") or [])
    if never:
        lines.append("Never add: " + ", ".join(never) + ".")
    lines.append("Use no text, letters, numbers or watermarks anywhere in the image.")
    return "\n".join(lines)


def _reference_block(ref_opaque: bool) -> str:
    s = "The attached image is the only reference for the character's design, proportions and colors."
    if ref_opaque:
        s += " Draw only the character from the reference, not its background."
    return s


def _background(transparent: bool, bg_hex) -> str:
    if transparent:
        return "Use a transparent background (real alpha), not a drawn checkerboard."
    return f"Use a flat solid {bg_hex} background with no gradient, the same color everywhere outside the character."


VARIED_RULE = (
    "The drawings must differ clearly in camera angle, distance and crop. Follow the framing note on each "
    "drawing, and never give two drawings the same camera. Most of them are not plain frontal standing poses. "
    "In a side view the face is in profile: show one eye and the mouth near the edge of the face, and the "
    "far arm and leg partly behind the body. In a three-quarter view turn the whole body, not only the face. "
    "In a high-angle view the top of the character is larger than the bottom, and in a low-angle view the "
    "bottom is larger. Where a drawing is cropped, cut it with a straight line drawn inside its own area; "
    "the drawing still keeps empty space around it and never runs into its neighbours.")
UNIFORM_RULE = ("Every drawing uses the same framing. The whole character stands facing front, at the same "
                "size and the same distance from the viewer in every drawing.")


def _varied(cfg: dict) -> bool:
    return cfg.get("framing", "varied") != "uniform"


def _emotion_line(n: int, e: dict, varied: bool) -> str:
    line = f"{n}. {e['name']} ({e['id']}): face: {e['face']}; pose: {e['pose']}."
    if varied and e.get("framing"):
        line += f" framing: {e['framing']}."
    return line


def sheet_prompt(cfg: dict, sheet: dict, emotions: dict, transparent: bool, bg_hex, ref_opaque: bool) -> str:
    layout = sheet["layout"]
    n = sum(layout)
    rows = [f"Row {i}: {k} drawings{', centered' if k < layout[0] else ''}." for i, k in enumerate(layout, 1)]
    sheet_block = "\n".join([
        f"Draw {n} separate drawings of this same character on one image, in {len(layout)} rows, "
        "in reading order from the top left.",
        " ".join(rows),
        "Each drawing stays fully inside its own area with wide empty space around it, so no two drawings touch, "
        "with no grid lines, no panels, no frames, no labels and no numbers.",
        "Each drawing shows only the character: no ground, no scenery, no shadow. " + _background(transparent, bg_hex),
        VARIED_RULE if _varied(cfg) else UNIFORM_RULE,
    ])
    expr = "\n".join(["Expressions, in reading order:"] +
                     [_emotion_line(i, emotions[eid], _varied(cfg)) for i, eid in enumerate(sheet["emotions"], 1)])
    return "\n\n".join([_character_block(cfg), _reference_block(ref_opaque), sheet_block, expr,
                        f"Style: {cfg['style']}"])


def single_prompt(cfg: dict, emotion: dict, transparent: bool, bg_hex, ref_opaque: bool) -> str:
    one = ("One single drawing of this character, centered, with generous empty margin on all sides. "
           "Only the character: no ground, no scenery, no shadow. " + _background(transparent, bg_hex))
    return "\n\n".join([_character_block(cfg), _reference_block(ref_opaque), one,
                        "Expression:\n" + _emotion_line(1, emotion, _varied(cfg)), f"Style: {cfg['style']}"])
