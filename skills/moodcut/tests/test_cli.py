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

    def test_split_reuses_a_received_sheet_for_free(self):
        self.ready()
        self.run_cli("plan")
        self.run_cli("make", "--approve", "1")
        used = self.run_cli("status")["requests_used"]
        import shutil
        shutil.rmtree(self.wd / "out")
        r = self.run_cli("split")
        self.assertEqual(len(r["passed"]), 9, r)
        self.assertEqual(len(list((self.wd / "out").glob("*.png"))), 9)
        self.assertEqual(self.run_cli("status")["requests_used"], used)  # 요청은 늘지 않는다

    def test_split_can_target_one_sheet_and_change_min_px(self):
        self.ready()
        self.run_cli("plan")
        self.run_cli("make", "--approve", "1")
        r = self.run_cli("split", "--sheet", "s01", "--min-px", "99999", code=1)
        self.assertEqual(r["passed"], [])
        self.assertTrue(all("TOO_SMALL" in v for v in r["failed"].values()), r["failed"])

    def test_failed_cell_does_not_leave_a_stale_output(self):
        # 떨어진 감정의 옛 파일이 out/에 남으면 통과한 것처럼 보인다
        self.ready()
        self.run_cli("plan")
        self.run_cli("make", "--approve", "1")
        self.assertEqual(len(list((self.wd / "out").glob("*.png"))), 9)
        self.run_cli("split", "--min-px", "99999", code=1)
        self.assertEqual(list((self.wd / "out").glob("*.png")), [])
        self.assertEqual(len(list((self.wd / "review" / "rejected").glob("*.png"))), 9)

    def _two(self, *sets):
        self.ready(("emotions", '[{"id": "a", "name": "a", "face": "f", "pose": "p"}, '
                                '{"id": "b", "name": "b", "face": "f", "pose": "p"}]'),
                   ("grid", '"2x2"'), *sets)
        self.run_cli("plan")
        self.run_cli("make", "--approve", "1")

    def test_split_respects_a_human_fail(self):
        self._two()
        self.run_cli("fail", "a", "--note", "표정이 아니다")
        r = self.run_cli("split")
        self.assertNotIn("a", r["passed"])
        self.assertFalse((self.wd / "out" / "a.png").exists())
        self.assertEqual(self.run_cli("status")["emotions"]["a"], "failed")

    def test_split_keeps_a_newer_result_from_another_sheet(self):
        self._two()
        self.run_cli("fail", "a")
        self.run_cli("retry")
        self.run_cli("make", "--approve", "1")          # r1-01이 a를 새로 만든다
        before = (self.wd / "out" / "a.png").read_bytes()
        self.run_cli("split", "--sheet", "s01", "--min-px", "99999", code=1)
        self.assertEqual((self.wd / "out" / "a.png").read_bytes(), before)

    def test_split_keys_an_opaque_sheet_in_an_old_work_folder(self):
        # 투명 여부를 기록하기 전에 만든 폴더. 파일을 보고 판단해야 통과분을 잃지 않는다
        self._two()
        from PIL import Image
        sh = Image.open(self.wd / "sheets" / "s01.png").convert("RGBA")
        flat = Image.new("RGBA", sh.size, (0, 255, 0, 255)); flat.alpha_composite(sh)
        flat.convert("RGB").save(self.wd / "sheets" / "s01.png")
        log = self.wd / "log.jsonl"
        log.write_text("\n".join(
            json.dumps({k: v for k, v in json.loads(line).items() if k not in ("transparent", "bg")},
                       ensure_ascii=False)
            for line in log.read_text(encoding="utf-8").splitlines() if line.strip()) + "\n", encoding="utf-8")
        self.run_cli("split")
        self.assertEqual(len(list((self.wd / "out").glob("*.png"))), 2)

    def test_split_skips_a_sheet_from_another_connection(self):
        self._two()
        self.run_cli("set", "connection", '"openai"')
        r = self.run_cli("split", code=1)
        self.assertEqual(r["passed"], [])
        self.assertTrue(any("연결" in x["reason"] for x in r["skipped"]), r["skipped"])
        self.assertEqual(self.run_cli("plan")["requests"], 1)  # 다시 뽑을 것으로 남는다

    def test_split_reports_an_unknown_sheet_id(self):
        self._two()
        r = self.run_cli("split", "--sheet", "s99", code=1)
        self.assertTrue(any("s99" in x["sheet"] for x in r["skipped"]), r["skipped"])

    def test_failed_send_keeps_the_previous_result(self):
        self._two()
        before = (self.wd / "out" / "a.png").read_bytes()
        env = {**self.env, "MOODCUT_MOCK_FAIL_AFTER": "0", "MOODCUT_MOCK_FAIL_CODE": "NO_IMAGE"}
        self.run_cli("single", "a", "--approve", "1", code=1, env=env)
        self.assertEqual((self.wd / "out" / "a.png").read_bytes(), before)

    def test_rejected_files_do_not_overwrite_each_other(self):
        self._two()
        self.run_cli("fail", "a")
        self.run_cli("split", "--sheet", "s01")   # 눈 판정을 존중하므로 a는 그대로 실패
        self.run_cli("retry")
        self.run_cli("make", "--approve", "1")
        self.run_cli("fail", "a")
        self.assertEqual(len(list((self.wd / "review" / "rejected").glob("a-out-*.png"))), 2)

    def test_cleanup_ignores_a_strange_thread_id(self):
        self.ready()
        home = self.wd / "codexhome"
        (home / "sessions").mkdir(parents=True)
        victim = home / "sessions" / "rollout-2026-11-28T00-00-00-someone-else.jsonl"
        victim.write_text("x")
        with (self.wd / "log.jsonl").open("a") as f:
            f.write('{"ts":"t","kind":"sheet","id":"s01","status":"generated","thread_id":"[a-z]*"}\n')
        env = {**self.env, "CODEX_HOME": str(home)}
        r = self.run_cli("cleanup", "--yes", env=env)
        self.assertTrue(victim.exists())
        self.assertEqual(r["deleted"], [])
        self.assertTrue(r["skipped_threads"])

    def test_cleanup_finds_threads_of_failed_requests(self):
        self.ready()
        home = self.wd / "codexhome"
        (home / "sessions").mkdir(parents=True)
        f = home / "sessions" / "rollout-x-tfail.jsonl"; f.write_text("x")
        with (self.wd / "log.jsonl").open("a") as fh:
            fh.write('{"ts":"t","kind":"sheet","id":"s01","status":"failed","thread_id":"tfail"}\n')
        r = self.run_cli("cleanup", env={**self.env, "CODEX_HOME": str(home)})
        self.assertIn("tfail", r["threads"])

    def test_split_without_any_sheet(self):
        self.ready()
        r = self.run_cli("split")
        self.assertEqual(r["sheets"], [])

    def test_preview_with_nothing_is_not_a_failure(self):
        self.ready()
        r = self.run_cli("preview")
        self.assertEqual(r["count"], 0)

    def test_cleanup_lists_then_deletes_only_own_threads(self):
        import os
        home = self.wd / "codexhome"
        (home / "sessions" / "2026" / "11").mkdir(parents=True)
        (home / "generated_images" / "mine").mkdir(parents=True)
        mine = home / "sessions" / "2026" / "11" / "rollout-2026-11-28T00-00-00-mine.jsonl"
        other = home / "sessions" / "2026" / "11" / "rollout-2026-11-28T00-00-00-other.jsonl"
        mine.write_text("x"); other.write_text("x")
        (self.wd / "log.jsonl").open("a").write(
            '{"ts":"t","kind":"sheet","id":"s01","status":"generated","thread_id":"mine"}\n')
        env = {**self.env, "CODEX_HOME": str(home)}
        r = self.run_cli("cleanup", env=env)
        self.assertEqual(r["deleted"], [])
        self.assertTrue(mine.exists())
        self.assertIn(str(mine), " ".join(r["would_delete"]))
        r = self.run_cli("cleanup", "--yes", env=env)
        self.assertFalse(mine.exists())
        self.assertTrue(other.exists())  # 남의 스레드는 건드리지 않는다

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
