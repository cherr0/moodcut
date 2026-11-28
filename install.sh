#!/usr/bin/env bash
# moodcut 스킬을 Claude Code와 Codex 스킬 폴더에 설치한다.
# 사용: ./install.sh [--claude] [--codex] [--link] [--yes]
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/skills/moodcut"
CLAUDE=0; CODEX=0; LINK=0; YES=0
for arg in "$@"; do
  case "$arg" in
    --claude) CLAUDE=1 ;;
    --codex) CODEX=1 ;;
    --link) LINK=1 ;;
    --yes|-y) YES=1 ;;
    -h|--help) sed -n '2,3p' "$0"; exit 0 ;;
    *) echo "알 수 없는 인자: $arg" >&2; exit 2 ;;
  esac
done
if [ "$CLAUDE" = 0 ] && [ "$CODEX" = 0 ]; then CLAUDE=1; CODEX=1; fi

targets=()
[ "$CLAUDE" = 1 ] && targets+=("$HOME/.claude/skills/moodcut")
[ "$CODEX" = 1 ] && targets+=("$HOME/.agents/skills/moodcut")

for dest in "${targets[@]}"; do
  if [ -e "$dest" ] || [ -L "$dest" ]; then
    if [ "$YES" = 0 ]; then
      # stdin이 닫혀 있으면(파이프, CI) read가 실패한다. set -e로 멈추지 않고 건너뛴다
      ans=""
      read -r -p "$dest 가 이미 있습니다. 덮어쓸까요? [y/N] " ans || ans=""
      case "$ans" in y|Y) ;; *) echo "건너뜀: $dest"; continue ;; esac
    fi
    rm -rf "$dest"
  fi
  mkdir -p "$(dirname "$dest")"
  if [ "$LINK" = 1 ]; then
    ln -s "$SRC" "$dest"
  else
    cp -R "$SRC" "$dest"
    find "$dest" -name "__pycache__" -type d -prune -exec rm -rf {} +
  fi
  echo "설치: $dest"
done

if ! python3 -c "import PIL, numpy" >/dev/null 2>&1; then
  echo "Pillow와 numpy가 필요합니다: python3 -m pip install pillow numpy"
fi
