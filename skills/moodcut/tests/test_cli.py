from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests import SKILL

SCRIPT = SKILL / "scripts" / "moodcut.py"


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wd = Path(self.tmp.name) / "work"
        self.env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "GEMINI_API_KEY")}

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args, code=0, env=None):
        p = subprocess.run([sys.executable, str(SCRIPT), args[0], str(self.wd), *args[1:]],
                           capture_output=True, text=True, env=env or self.env, timeout=300)
        self.assertEqual(p.returncode, code, f"{args}: {p.stdout}\n{p.stderr}")
        return json.loads(p.stdout)

    def ready(self, *sets):
        self.run_cli("setup", "--sample")
        self.run_cli("set", "connection", '"mock"')
        for k, v in sets:
            self.run_cli("set", k, v)

    def test_setup_blank_reports_missing(self):
        r = self.run_cli("setup")
        self.assertEqual(r["missing"], ["name", "reference", "features", "connection"])
        self.assertTrue((self.wd / "character.json").exists())

    def test_setup_does_not_overwrite(self):
        self.run_cli("setup", "--sample")
        self.run_cli("set", "name", '"Mine"')
        self.run_cli("setup", "--sample")
        self.assertEqual(json.loads((self.wd / "character.json").read_text())["name"], "Mine")

    def test_end_to_end_mock(self):
        self.ready()
        p = self.run_cli("plan")
        self.assertEqual((p["requests"], p["billing"]), (1, "free"))
        self.assertEqual(self.run_cli("plan")["requests"], 1)  # 다시 불러도 새로 나누지 않는다
        r = self.run_cli("make", "--approve", "1")
        self.assertEqual(len(r["passed"]), 9, r)
        self.assertEqual(len(list((self.wd / "out").glob("*.png"))), 9)
        self.assertTrue((self.wd / "sheets" / "s01.png").exists())
        pv = self.run_cli("preview")
        self.assertTrue((self.wd / pv["path"]).exists())
        self.assertEqual(self.run_cli("plan")["requests"], 0)
        st = self.run_cli("status")
        self.assertEqual(set(st["emotions"].values()), {"passed"})

    def test_make_without_matching_approve(self):
        self.ready()
        self.run_cli("plan")
        r = self.run_cli("make", "--approve", "2", code=4)
        self.assertEqual(r["requests"], 1)
        self.assertFalse((self.wd / "sheets").exists())

    def test_resume_requires_remaining_count(self):
        self.ready(("emotions", '"basic-12"'), ("grid", '"2x2"'))
        self.assertEqual(self.run_cli("plan")["requests"], 3)
        env = {**self.env, "MOODCUT_MOCK_FAIL_AFTER": "1"}
        r = self.run_cli("make", "--approve", "3", code=6, env=env)
        self.assertEqual(r["remaining"], 2)
        self.assertEqual(self.run_cli("plan")["requests"], 2)
        self.run_cli("make", "--approve", "3", code=4)
        self.assertEqual(len(self.run_cli("make", "--approve", "2")["passed"]), 8)

    def test_approval_is_tied_to_connection(self):
        self.ready()
        self.assertEqual(self.run_cli("plan")["billing"], "free")
        self.run_cli("set", "connection", '"openai"')
        r = self.run_cli("make", "--approve", "1", code=4)
        self.assertIn("connection", json.dumps(r))
        self.assertFalse((self.wd / "sheets").exists())
        p = self.run_cli("plan")
        self.assertEqual((p["requests"], p["billing"]), (1, "credit"))

    def test_plan_replans_after_emotions_change(self):
        self.ready()
        self.run_cli("plan")
        self.run_cli("set", "emotions", '[{"id": "envy", "name": "부러움", "face": "f", "pose": "p"}]')
        p = self.run_cli("plan")
        self.assertEqual(p["requests"], 1)
        self.assertEqual(p["sheets"][0]["emotions"], ["envy"])
        self.assertEqual(self.run_cli("make", "--approve", "1")["passed"], ["envy"])

    def test_plan_replans_after_grid_change(self):
        self.ready()
        self.assertEqual(self.run_cli("plan")["requests"], 1)
        self.run_cli("set", "grid", '"2x2"')
        self.assertEqual(self.run_cli("plan")["requests"], 3)

    def test_failed_single_leaves_no_stale_plan(self):
        self.ready(("connection", '"gemini"'), ("credit.gemini_model", '"m"'))
        self.run_cli("single", "joy", "--approve", "1", code=3)
        p = self.run_cli("plan")
        self.assertEqual(len(p["sheets"][0]["emotions"]), 9)

    def test_switching_connection_replans_everything(self):
        self.ready()
        self.run_cli("plan")
        self.assertEqual(len(self.run_cli("make", "--approve", "1")["passed"]), 9)
        self.run_cli("set", "connection", '"openai"')
        p = self.run_cli("plan")
        self.assertEqual(p["requests"], 1)
        self.assertEqual(len(p["sheets"][0]["emotions"]), 9)

    def test_unhandled_error_reports_json_exit_5(self):
        self.ready()
        self.run_cli("set", "credit", "null")
        r = self.run_cli("set", "credit.gemini_model", '"m"', code=5)
        self.assertIn("error", r)

    def _two_emotions(self):
        self.ready(("emotions", '[{"id": "a", "name": "a", "face": "f", "pose": "p"}, '
                                '{"id": "b", "name": "b", "face": "f", "pose": "p"}]'),
                   ("grid", '"2x2"'))
        self.run_cli("plan")

    def test_requests_used_counts_a_sent_request_that_failed(self):
        # 보냈는데 그림이 안 온 경우. 한도 · 요금은 이미 썼다
        self._two_emotions()
        env = {**self.env, "MOODCUT_MOCK_FAIL_AFTER": "0", "MOODCUT_MOCK_FAIL_CODE": "NO_IMAGE"}
        self.run_cli("make", "--approve", "1", code=1, env=env)
        self.assertEqual(self.run_cli("status")["requests_used"], 1)

    def test_quota_stop_is_not_counted_as_used(self):
        # 429는 처리되지 않은 요청이다. 사용량에 넣으면 많게 보인다
        self._two_emotions()
        env = {**self.env, "MOODCUT_MOCK_FAIL_AFTER": "0"}
        self.run_cli("make", "--approve", "1", code=6, env=env)
        self.assertEqual(self.run_cli("status")["requests_used"], 0)

    def test_missing_setup_exit_2(self):
        self.run_cli("setup", "--sample")
        r = self.run_cli("plan", code=2)
        self.assertEqual(r["missing"], ["connection"])

    def test_no_setup_exit_2(self):
        self.run_cli("plan", code=2)

    def test_unavailable_connection_exit_3(self):
        self.ready(("connection", '"gemini"'), ("credit.gemini_model", '"m"'))
        self.assertEqual(self.run_cli("plan")["billing"], "credit")
        r = self.run_cli("make", "--approve", "1", code=3)
        self.assertIn("GEMINI_API_KEY", r["guide"])

    def test_custom_emotions_need_cues(self):
        self.ready(("emotions", '[{"id": "envy", "name": "부러움"}]'))
        self.assertEqual(self.run_cli("plan", code=2)["needs_cues"], ["envy"])

    def test_retry_flow(self):
        self.ready()
        self.run_cli("plan")
        self.run_cli("make", "--approve", "1")
        f = self.run_cli("fail", "joy", "sad")
        self.assertEqual(sorted(f["failed"]), ["joy", "sad"])
        self.assertFalse((self.wd / "out" / "joy.png").exists())
        r = self.run_cli("retry")
        self.assertEqual(r["requests"], 1)
        self.assertEqual(r["sheets"][0]["id"], "r1-01")
        self.assertEqual(r["sheets"][0]["layout"], [2])
        m = self.run_cli("make", "--approve", "1")
        self.assertEqual(sorted(m["passed"]), ["joy", "sad"])

    def test_retry_limit_exhausts(self):
        self.ready(("emotions", '[{"id": "envy", "name": "부러움", "face": "f", "pose": "p"}]'))
        self.run_cli("plan")
        self.run_cli("make", "--approve", "1")
        for _ in range(2):
            self.run_cli("fail", "envy")
            self.run_cli("retry")
            self.run_cli("make", "--approve", "1")
        self.run_cli("fail", "envy")
        r = self.run_cli("retry")
        self.assertEqual((r["requests"], r["exhausted"]), (0, ["envy"]))

    def test_fail_unknown_id(self):
        self.ready()
        self.run_cli("fail", "nope", code=2)

    def test_single(self):
        self.ready(("outline", "true"))
        self.run_cli("single", "joy", "--approve", "2", code=4)
        r = self.run_cli("single", "joy", "--approve", "1")
        self.assertEqual(r["passed"], ["joy"])
        self.assertTrue((self.wd / "outlined" / "joy.png").exists())


if __name__ == "__main__":
    unittest.main()
