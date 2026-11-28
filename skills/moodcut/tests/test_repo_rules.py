from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from tests import PRESETS, SAMPLE, SKILL
from mclib import config

REPO = SKILL.parent.parent


class SampleTest(unittest.TestCase):
    def test_sample_is_valid(self):
        cfg = config._merge(config.blank(), json.loads((SAMPLE / "character.json").read_text(encoding="utf-8")))
        self.assertEqual(config.missing(cfg), ["connection"])
        self.assertEqual(config.validate(cfg, SAMPLE, PRESETS), {"errors": [], "warnings": []})
        im = Image.open(SAMPLE / "test-character.png")
        self.assertEqual(im.mode, "RGBA")
        a = np.array(im)[:, :, 3]
        self.assertEqual(int(a[0, 0]) + int(a[0, -1]) + int(a[-1, 0]) + int(a[-1, -1]), 0)

    def test_sample_is_one_figure(self):
        from mclib import split
        a = np.array(Image.open(SAMPLE / "test-character.png"))[:, :, 3] > split.SOLID
        self.assertEqual(split.figure_count(a), 1)


# 레포에 들어가면 안 되는 낱말 목록. 목록 자체가 개인 정보라 레포 밖에 둔다.
# tests/.local-banned.txt 에 한 줄에 하나씩 적으면 이 검사가 돈다. 없으면 건너뛴다.
BANNED_FILE = Path(__file__).resolve().parent / ".local-banned.txt"

SKIP_DIRS = {".git", ".venv", ".superpowers", "__pycache__"}


def text_files():
    for root, dirs, files in os.walk(REPO):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if f.endswith((".py", ".md", ".json", ".sh")) or f in ("LICENSE", ".gitignore"):
                p = Path(root) / f
                if p.name != "test_repo_rules.py":
                    yield p


class RepoRulesTest(unittest.TestCase):
    def test_no_banned_words(self):
        if not BANNED_FILE.exists():
            self.skipTest(f"{BANNED_FILE.name}이 없다(선택 검사)")
        words = [w.strip() for w in BANNED_FILE.read_text(encoding="utf-8").splitlines()
                 if w.strip() and not w.startswith("#")]
        if not words:
            self.skipTest("낱말 목록이 비었다")
        pat = re.compile(r"(?<![\w])(" + "|".join(map(re.escape, words)) + r")(?![\w])", re.IGNORECASE)
        hits = []
        for p in text_files():
            for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                m = pat.search(line)
                if m:
                    hits.append(f"{p.relative_to(REPO)}:{n}: {m.group(0)}")
        self.assertEqual(hits, [])

    def test_banned_pattern_ignores_word_parts(self):
        pat = re.compile(r"(?<![\w])gate(?![\w])", re.IGNORECASE)
        self.assertIsNone(pat.search("navigate aggregate"))
        self.assertIsNotNone(pat.search("a gate here"))

    def test_skill_frontmatter(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        lines = text.splitlines()
        self.assertEqual(lines[0], "---")
        head = text.split("---")[1]
        self.assertIn("name: moodcut", head)
        desc = [l for l in head.splitlines() if l.startswith("description:")][0]
        self.assertIn("감정", desc)
        self.assertIn("emotion", desc.lower())

    def test_docs_exist(self):
        for rel in ["README.md", "LICENSE", "install.sh", "skills/moodcut/guide/connect.md",
                    "skills/moodcut/guide/setup.md", "skills/moodcut/guide/review.md", "skills/moodcut/guide/trouble.md"]:
            self.assertTrue((REPO / rel).exists(), rel)
        self.assertIn("MIT", (REPO / "LICENSE").read_text(encoding="utf-8"))

    def test_install_survives_closed_stdin(self):
        with tempfile.TemporaryDirectory() as home:
            env = {**os.environ, "HOME": home}
            subprocess.run(["bash", str(REPO / "install.sh"), "--claude", "--yes"],
                           capture_output=True, text=True, env=env, timeout=60, check=True)
            # 이미 설치된 상태에서 stdin이 닫힌 채 다시 실행해도 멈추지 않는다
            p = subprocess.run(["bash", str(REPO / "install.sh"), "--claude"], capture_output=True, text=True,
                               env=env, timeout=60, stdin=subprocess.DEVNULL)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertTrue((Path(home) / ".claude/skills/moodcut/SKILL.md").exists())

    def test_install_into_temp_home(self):
        with tempfile.TemporaryDirectory() as home:
            p = subprocess.run(["bash", str(REPO / "install.sh"), "--yes"], capture_output=True, text=True,
                               env={**os.environ, "HOME": home}, timeout=60)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            for target in (".claude/skills/moodcut", ".agents/skills/moodcut"):
                self.assertTrue((Path(home) / target / "SKILL.md").exists(), target)
                self.assertFalse(list((Path(home) / target).rglob("__pycache__")))
            p = subprocess.run(["bash", str(REPO / "install.sh"), "--claude", "--link", "--yes"], capture_output=True,
                               text=True, env={**os.environ, "HOME": home}, timeout=60)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertTrue((Path(home) / ".claude/skills/moodcut").is_symlink())


if __name__ == "__main__":
    unittest.main()
