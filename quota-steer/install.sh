#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v codex >/dev/null 2>&1; then
  for exe in /Applications/{ChatGPT,Codex}.app/Contents/Resources/{codex-cli/CodexCLI.app/Contents/MacOS/codex,codex}; do
    if [[ -x "$exe" ]]; then export PATH="$(dirname "$exe"):$PATH"; break; fi
  done
fi
command -v codex >/dev/null || { echo '请先安装 ChatGPT 桌面版或 Codex CLI。'; exit 1; }
if [[ "${1:-}" == "--remove" ]]; then
  codex plugin remove quota-steer@quota-steer-local
  codex plugin marketplace remove quota-steer-local
  echo '已移除插件和本地市场。'
  exit
fi
python3 -I -B -c 'import sys;assert sys.version_info >= (3,9),"需要 Python 3.9 或更高版本"'
codex plugin marketplace add "$PWD"
codex plugin add quota-steer@quota-steer-local
echo '请在设置 → Hooks 检查并信任额度收尾的三个钩子，再在新对话单独发送「额度状态」。'
