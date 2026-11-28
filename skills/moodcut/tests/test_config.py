from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from tests import PRESETS
from mclib import config


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wd = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _ref(self, opaque=False, name="ref.png"):
        if opaque:
            im = Image.new("RGB", (64, 64), (255, 255, 255))
        else:
            im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            im.paste((200, 50, 50, 255), (16, 16, 48, 48))
        im.save(self.wd / name)
        return name

    def _cfg(self, **kw):
        c = {**config.blank(), "name": "A", "reference": self._ref(), "features": ["round body"], "connection": "mock"}
        c.update(kw)
        return c

    def test_blank_has_required_none(self):
        cfg = config.blank()
        self.assertEqual(config.missing(cfg), ["name", "reference", "features", "connection"])
        self.assertEqual(cfg["grid"], "3x3")
        self.assertEqual(cfg["emotions"], "basic-9")

    def test_gemini_needs_model(self):
        cfg = self._cfg(connection="gemini")
        self.assertEqual(config.missing(cfg), ["credit.gemini_model"])

    def test_valid_config_has_no_errors(self):
        v = config.validate(self._cfg(), self.wd, PRESETS)
        self.assertEqual(v, {"errors": [], "warnings": []})

    def test_validate_rejects_bad_grid_and_connection(self):
        v = config.validate(self._cfg(grid="5x5", connection="dalle", reference="nope.png"), self.wd, PRESETS)
        self.assertEqual(len(v["errors"]), 3, v)

    def test_opaque_reference_warns(self):
        cfg = self._cfg(reference=self._ref(opaque=True, name="ref.jpg.png"))
        v = config.validate(cfg, self.wd, PRESETS)
        self.assertEqual(v["errors"], [])
        self.assertTrue(any(w.startswith("REF_OPAQUE") for w in v["warnings"]), v)

    def test_custom_emotion_id_rules(self):
        cfg = self._cfg(emotions=[{"id": "기쁨 1", "name": "기쁨"}, {"id": "envy", "name": "부러움"}])
        v = config.validate(cfg, self.wd, PRESETS)
        self.assertTrue(any("기쁨 1" in e for e in v["errors"]), v)
        self.assertFalse(any("envy" in e for e in v["errors"]), v)

    def test_id_rejects_trailing_newline(self):
        cfg = self._cfg(emotions=[{"id": "joy\n", "name": "기쁨"}])
        self.assertTrue(config.validate(cfg, self.wd, PRESETS)["errors"])

    def test_duplicate_emotion_id_is_error(self):
        cfg = self._cfg(emotions=[{"id": "joy", "name": "a"}, {"id": "joy", "name": "b"}])
        self.assertTrue(config.validate(cfg, self.wd, PRESETS)["errors"])

    def test_emotion_items_must_be_objects(self):
        v = config.validate(self._cfg(emotions=["joy", "sad"]), self.wd, PRESETS)
        self.assertTrue(v["errors"])

    def test_never_must_be_a_list(self):
        # 문자열을 주면 프롬프트에서 글자 단위로 쪼개진다
        self.assertTrue(config.validate(self._cfg(never="hat"), self.wd, PRESETS)["errors"])
        self.assertEqual(config.validate(self._cfg(never=["hat"]), self.wd, PRESETS)["errors"], [])

    def test_unknown_preset_is_error(self):
        self.assertTrue(config.validate(self._cfg(emotions="nope-5"), self.wd, PRESETS)["errors"])

    def test_resolve_preset_and_missing_cues(self):
        ems, need = config.resolve_emotions({**config.blank(), "emotions": "basic-9"}, PRESETS)
        self.assertEqual([e["id"] for e in ems][:3], ["calm", "joy", "sad"])
        self.assertEqual(len(ems), 9)
        self.assertEqual(need, [])
        ems, need = config.resolve_emotions({**config.blank(), "emotions": [{"id": "envy", "name": "부러움"}]}, PRESETS)
        self.assertEqual(need, ["envy"])
        self.assertEqual(ems[0]["face"], "")

    def test_framing_default_and_validation(self):
        self.assertEqual(config.blank()["framing"], "varied")
        self.assertTrue(config.validate(self._cfg(framing="sideways"), self.wd, PRESETS)["errors"])
        self.assertEqual(config.validate(self._cfg(framing="uniform"), self.wd, PRESETS)["errors"], [])

    def test_presets_carry_framing(self):
        for name in ("basic-9", "basic-12"):
            ems, _ = config.resolve_emotions({**config.blank(), "emotions": name}, PRESETS)
            self.assertTrue(all(e["framing"] for e in ems), name)
            self.assertEqual(len({e["framing"] for e in ems}), len(ems), f"{name}: 구도가 겹친다")

    def test_presets_cover_camera_families(self):
        for name in ("basic-9", "basic-12"):
            fr = " | ".join(e["framing"] for e in config.resolve_emotions(
                {**config.blank(), "emotions": name}, PRESETS)[0]).lower()
            for family in ("side view", "low angle", "high angle", "three-quarter"):
                self.assertIn(family, fr, f"{name}: {family} 없음")
            self.assertGreaterEqual(fr.count("cut off at"), 2, name)

    def test_custom_emotion_without_framing_is_allowed(self):
        ems, need = config.resolve_emotions(
            {**config.blank(), "emotions": [{"id": "envy", "name": "부러움", "face": "f", "pose": "p"}]}, PRESETS)
        self.assertEqual(need, [])
        self.assertEqual(ems[0]["framing"], "")

    def test_basic_12_extends_basic_9(self):
        nine, _ = config.resolve_emotions({**config.blank(), "emotions": "basic-9"}, PRESETS)
        twelve, _ = config.resolve_emotions({**config.blank(), "emotions": "basic-12"}, PRESETS)
        self.assertEqual([e["id"] for e in twelve], [e["id"] for e in nine] + ["thankful", "sorry", "sleepy"])
        self.assertTrue(all(e["face"] and e["pose"] for e in twelve))

    def test_save_load_roundtrip_keeps_korean(self):
        config.save(self.wd, {"name": "기쁨이", "grid": "2x2"})
        self.assertIn("기쁨이", (self.wd / "character.json").read_text(encoding="utf-8"))
        cfg = config.load(self.wd)
        self.assertEqual(cfg["grid"], "2x2")
        self.assertEqual(cfg["style"], config.DEFAULTS["style"])
        self.assertIsNone(cfg["connection"])

    def test_load_missing_raises(self):
        with self.assertRaises(FileNotFoundError):
            config.load(self.wd)


if __name__ == "__main__":
    unittest.main()
