from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

from PIL import Image

from tests import fixtures
from mclib import providers, split
from mclib.providers import subscription

CFG = {"name": "T", "features": ["x"], "connection": "mock"}


def make_ref(path: Path):
    im = Image.new("RGBA", (500, 500), (0, 0, 0, 0))
    from PIL import ImageDraw
    fixtures.draw_figure(ImageDraw.Draw(im), 50, 50, 400, 3, (240, 190, 60))
    im.save(path)
    return path


class MockTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wd = Path(self.tmp.name)
        self.ref = make_ref(self.wd / "ref.png")

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop("MOODCUT_MOCK_FAIL_AFTER", None)

    def test_mock_attributes_and_check(self):
        p = providers.get_provider("mock", CFG)
        self.assertEqual((p.name, p.transparent, p.billing), ("mock", True, "free"))
        self.assertTrue(p.check()["ok"])

    def test_mock_sheet_splits_back(self):
        p = providers.get_provider("mock", CFG)
        r = p.generate("x", [self.ref], self.wd / "s.png", [3, 3, 3])
        self.assertTrue(r["ok"], r)
        cells = split.split_sheet(Image.open(self.wd / "s.png"), [3, 3, 3])
        self.assertEqual(len(cells), 9)
        self.assertTrue(all(c["figures"] == 1 and not c["touches_cut"] for c in cells))

    def test_mock_ragged_and_single(self):
        p = providers.get_provider("mock", CFG)
        self.assertTrue(p.generate("x", [self.ref], self.wd / "r.png", [3, 2])["ok"])
        self.assertEqual(len(split.split_sheet(Image.open(self.wd / "r.png"), [3, 2])), 5)
        self.assertTrue(p.generate("x", [self.ref], self.wd / "one.png", None)["ok"])
        self.assertEqual(Image.open(self.wd / "one.png").mode, "RGBA")

    def test_mock_fail_after(self):
        os.environ["MOODCUT_MOCK_FAIL_AFTER"] = "1"
        p = providers.get_provider("mock", CFG)
        self.assertTrue(p.generate("x", [self.ref], self.wd / "a.png", [2])["ok"])
        r = p.generate("x", [self.ref], self.wd / "b.png", [2])
        self.assertEqual((r["ok"], r["code"]), (False, "QUOTA"))

    def test_unknown_provider(self):
        with self.assertRaises(KeyError):
            providers.get_provider("dalle", CFG)


class SubscriptionTest(unittest.TestCase):
    def test_child_env_strips_keys(self):
        env = subscription.child_env({"OPENAI_API_KEY": "k", "CODEX_ACCESS_TOKEN": "t", "PATH": "/bin"})
        self.assertNotIn("OPENAI_API_KEY", env)
        self.assertNotIn("CODEX_ACCESS_TOKEN", env)
        self.assertEqual(env["PATH"], "/bin")

    def test_child_env_strips_codex_api_key(self):
        self.assertNotIn("CODEX_API_KEY", subscription.child_env({"CODEX_API_KEY": "k"}))

    def test_build_cmd_separates_stdin_marker(self):
        cmd = subscription.build_cmd([Path("/a.png")])
        self.assertEqual(cmd[-4:], ["-i", "/a.png", "--", "-"])

    def test_quota_words_cover_common_phrasings(self):
        for msg in ["rate_limit_exceeded", "You have reached your usage limit", "limit reached for images",
                    "429 Too Many Requests", "quota exceeded"]:
            self.assertEqual(subscription.parse_events(
                [json.dumps({"type": "turn.failed", "error": {"message": msg}})])["code"], "QUOTA", msg)

    def test_build_cmd_refs_before_stdin(self):
        cmd = subscription.build_cmd([Path("/a.png")])
        self.assertEqual(cmd[:3], ["codex", "exec", "--json"])
        self.assertEqual(cmd[-4:], ["-i", "/a.png", "--", "-"])
        self.assertIn("--ignore-user-config", cmd)
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", cmd)

    def test_instruction_passes_prompt_verbatim(self):
        text = subscription.instruction("Draw 9 drawings.\nRow 1: 3 drawings.")
        self.assertTrue(text.endswith("=== PROMPT ===\nDraw 9 drawings.\nRow 1: 3 drawings."))
        self.assertIn("exactly one image", text.lower())
        # 실측(2026-11-13): Codex 내장 imagegen에는 transparent_background 인자가 없다.
        # 없는 인자를 시키면 모델이 스킬 문서를 읽어 보느라 한 턴을 더 쓴다.
        self.assertNotIn("transparent_background", text)
        self.assertIn("real alpha", text.lower())

    def test_parse_events_quota(self):
        ev = ['{"type":"thread.started","thread_id":"t1"}', 'not json',
              '{"type":"turn.failed","error":{"message":"429 usage limit reached"}}']
        r = subscription.parse_events(ev)
        self.assertEqual(r["thread_id"], "t1")
        self.assertEqual(r["code"], "QUOTA")
        self.assertIn("usage limit", r["error"])

    def test_parse_events_ok_and_auth(self):
        self.assertEqual(subscription.parse_events(['{"type":"thread.started","thread_id":"t9"}'])["code"], "")
        r = subscription.parse_events(['{"type":"error","message":"401 Unauthorized: please login"}'])
        self.assertEqual(r["code"], "AUTH")

    def test_login_state(self):
        self.assertTrue(subscription.logged_in_with_chatgpt("Logged in using ChatGPT"))
        self.assertFalse(subscription.logged_in_with_chatgpt("Logged in using an API key - sk-***"))
        self.assertFalse(subscription.logged_in_with_chatgpt("Not logged in"))

    def test_timeout_still_collects_finished_image(self):
        import subprocess as sp
        with tempfile.TemporaryDirectory() as t:
            home = Path(t) / "codex"
            (home / "generated_images" / "t5").mkdir(parents=True)
            Image.new("RGBA", (6, 6)).save(home / "generated_images" / "t5" / "x.png")
            out = Path(t) / "out.png"
            err = sp.TimeoutExpired(["codex"], 1, output='{"type":"thread.started","thread_id":"t5"}\n')
            with unittest.mock.patch.dict(os.environ, {"CODEX_HOME": str(home)}), \
                 unittest.mock.patch.object(subscription.subprocess, "run", side_effect=err):
                r = subscription.SubscriptionProvider({}, Path(t)).generate("p", [], out, None)
            self.assertTrue(r["ok"], r)
            self.assertTrue(out.exists())
            self.assertEqual(Image.open(out).size, (6, 6))

    def test_collect_by_thread_not_time(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t)
            (home / "generated_images" / "t1").mkdir(parents=True)
            (home / "generated_images" / "t2").mkdir(parents=True)
            Image.new("RGBA", (4, 4)).save(home / "generated_images" / "t1" / "a.png")
            time.sleep(0.02)
            Image.new("RGBA", (8, 8)).save(home / "generated_images" / "t2" / "b.png")
            out = home / "out.png"
            self.assertTrue(subscription.collect("t1", out, home))
            self.assertEqual(Image.open(out).size, (4, 4))
            self.assertFalse(subscription.collect("t3", home / "none.png", home))
            self.assertFalse(subscription.collect("", home / "none.png", home))


if __name__ == "__main__":
    unittest.main()
