from __future__ import annotations

import unittest

from tests import PRESETS
from mclib import config, prompt

CFG = {**config.blank(), "name": "Pip", "reference": "ref.png",
       "features": ["teardrop-shaped round body, warm yellow", "one green leaf on top"], "connection": "mock"}
EMO = {e["id"]: e for e in config.resolve_emotions({"emotions": "basic-9"}, PRESETS)[0]}
CFG_UNIFORM = {**CFG, "framing": "uniform"}
SHEET = {"id": "s01", "layout": [3, 3, 3], "emotions": list(EMO)}


class PromptTest(unittest.TestCase):
    def test_sheet_prompt_parts(self):
        sheet = {"id": "s01", "layout": [3, 2], "emotions": ["calm", "joy", "sad", "angry", "proud"]}
        p = prompt.sheet_prompt(CFG, sheet, EMO, True, None, False)
        for s in ["5 separate drawings", "Row 1: 3 drawings", "Row 2: 2 drawings", "no grid lines",
                  "transparent background", "1. 평온 (calm):", "5. 뿌듯 (proud):", "Pip"]:
            self.assertIn(s, p)
        self.assertIn(CFG["features"][0], p)
        self.assertIn(EMO["joy"]["pose"], p)
        self.assertLess(p.index("1. 평온"), p.index("5. 뿌듯"))
        self.assertLess(p.index(CFG["features"][0]), p.index("5 separate drawings"))
        self.assertTrue(p.rstrip().endswith(CFG["style"]))

    def test_full_rows_not_marked_centered(self):
        p = prompt.sheet_prompt(CFG, SHEET, EMO, True, None, False)
        self.assertIn("Row 3: 3 drawings.", p)
        self.assertNotIn("centered", p.split("Row 1:")[1].split("\n")[0])

    def test_varied_framing_adds_rule_and_cues(self):
        p = prompt.sheet_prompt(CFG, SHEET, EMO, True, None, False)
        self.assertIn("camera angle", p.lower())
        self.assertIn(EMO["sad"]["framing"], p)
        self.assertIn("framing:", p)
        # 잘린 그림도 칸 안에서 선으로 자른다. 칸 경계에 닿으면 검수에서 떨어진다
        self.assertIn("straight line", p.lower())

    def test_character_block_allows_camera_angle(self):
        p = prompt.sheet_prompt(CFG, SHEET, EMO, True, None, False)
        # 특징을 "모든 그림에서 똑같이"라고 못 박으면 측면 · 3/4를 그릴 수 없다(실측 2026-11-13)
        self.assertNotIn("exactly the same in every drawing", p)
        self.assertIn("camera angle", p.split("Draw 9")[0])

    def test_varied_rule_says_what_the_face_does_off_axis(self):
        p = prompt.sheet_prompt(CFG, SHEET, EMO, True, None, False)
        low = p.lower()
        self.assertIn("side view", low)
        self.assertIn("near the edge", low)

    def test_uniform_framing_drops_cues(self):
        p = prompt.sheet_prompt(CFG_UNIFORM, SHEET, EMO, True, None, False)
        self.assertNotIn("framing:", p)
        self.assertNotIn(EMO["sad"]["framing"], p)
        self.assertIn("same framing", p.lower())

    def test_single_keeps_framing_cue(self):
        self.assertIn(EMO["tired"]["framing"], prompt.single_prompt(CFG, EMO["tired"], True, None, False))
        self.assertNotIn(EMO["tired"]["framing"], prompt.single_prompt(CFG_UNIFORM, EMO["tired"], True, None, False))

    def test_chroma_background_line(self):
        p = prompt.sheet_prompt(CFG, SHEET, EMO, False, "#00FF00", False)
        self.assertIn("#00FF00", p)
        self.assertNotIn("transparent background", p)

    def test_opaque_reference_adds_character_only_line(self):
        self.assertIn("not its background", prompt.single_prompt(CFG, EMO["joy"], True, None, True))
        self.assertNotIn("not its background", prompt.single_prompt(CFG, EMO["joy"], True, None, False))

    def test_never_list_and_no_text_rule(self):
        p = prompt.single_prompt({**CFG, "never": ["hat"]}, EMO["joy"], True, None, False)
        self.assertIn("hat", p)
        self.assertIn("no text", p.lower())

    def test_single_prompt_one_drawing(self):
        p = prompt.single_prompt(CFG, EMO["joy"], True, None, False)
        self.assertIn("one single drawing", p.lower())
        self.assertIn("기쁨 (joy)", p)
        self.assertNotIn("Row 1", p)


if __name__ == "__main__":
    unittest.main()
