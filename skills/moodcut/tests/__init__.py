"""시험 공용: scripts/를 import 경로에 넣는다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(SKILL / "scripts"))
PRESETS = SKILL / "presets"
SAMPLE = SKILL / "sample"
