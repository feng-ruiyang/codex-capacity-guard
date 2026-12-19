#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v codex >/dev/null 2>&1; then
  for exe in /Applications/{ChatGPT,Codex}.app/Contents/Resources/{codex-cli/CodexCLI.app/Contents/MacOS/codex,codex}; do
    if [[ -x "$exe" ]]; then export PATH="$(dirname "$exe"):$PATH"; break; fi
  done
fi
command -v codex >/dev/null || { echo '请先安装 ChatGPT 桌面版或 Codex CLI。'; exit 1; }
bin_dir="$HOME/.local/bin"
entry="$bin_dir/quota-steer"
target="$(pwd -P)/bin/quota-steer"
if [[ "${1:-}" == "--remove" ]]; then
  codex plugin remove quota-steer@quota-steer-local
  codex plugin marketplace remove quota-steer-local
  if [[ -L "$entry" && "$(readlink "$entry")" == "$target" ]]; then
    unlink "$entry"
  fi
  echo '已移除本插件、本地市场和对应终端命令。'
  exit
fi
python3 -I -B -c 'import sys;assert sys.version_info >= (3,9),"需要 Python 3.9 或更高版本"'
if [[ -e "$entry" || -L "$entry" ]]; then
  if [[ ! -L "$entry" || "$(readlink "$entry")" != "$target" ]]; then
    echo "已有其他命令 $entry，停止安装以免覆盖。" >&2
    exit 1
  fi
fi
mkdir -p "$bin_dir"
codex plugin marketplace add "$PWD"
codex plugin add quota-steer@quota-steer-local
if [[ ! -L "$entry" ]]; then ln -s "$target" "$entry"; fi
echo "已安装 $entry"
echo '首次使用请在 codex 交互终端输入 /hooks，检查并信任额度收尾的三项钩子，然后运行 quota-steer doctor。'
case ":$PATH:" in
  *":$bin_dir:"*) ;;
  *) echo '当前终端可执行 export PATH="$HOME/.local/bin:$PATH"' ;;
esac
