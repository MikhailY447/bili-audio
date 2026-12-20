#!/bin/bash
# B站视频 / 音频提取 —— macOS 安装程序
set -u
cd "$(dirname "$0")" || exit 1

echo ""
echo "  B站视频 / 音频提取 安装程序（macOS）"
echo "  ────────────────────────────────"
echo ""

PY=""
for cand in python3 python3.13 python3.12 python3.11 python3.10; do
  if command -v "$cand" >/dev/null 2>&1; then
    if "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
      PY="$cand"
      break
    fi
  fi
done
if [ -z "$PY" ]; then
  echo "  没有找到 Python 3.10 或更高版本。"
  echo "  请先安装：https://www.python.org/downloads/macos/"
  read -r -p "  按回车退出" _
  exit 1
fi
echo "  Python：$(command -v "$PY")"

WHEEL="$(ls bili_audio-*.whl 2>/dev/null | head -n 1)"
if [ -z "$WHEEL" ]; then
  echo "  找不到 bili_audio-*.whl，请把 zip 完整解压后再运行。"
  read -r -p "  按回车退出" _
  exit 1
fi

VENV="$HOME/.bili-audio/venv"
echo "  正在安装，请稍等…"
if ! "$PY" -m venv "$VENV" >/dev/null 2>&1; then
  echo "  创建 Python 环境失败。请用 python.org 的安装包装一个 3.10+ 的 Python 再试。"
  read -r -p "  按回车退出" _
  exit 1
fi
if ! "$VENV/bin/python" -m pip install --upgrade --disable-pip-version-check --quiet "$PWD/$WHEEL"; then
  echo "  安装失败，把上面的提示发给作者。"
  read -r -p "  按回车退出" _
  exit 1
fi

LAUNCHER="$HOME/Desktop/B站视频、音频提取.command"
mkdir -p "$HOME/Desktop"
cat > "$LAUNCHER" <<EOF
#!/bin/bash
exec "$VENV/bin/python" -m bili_audio.gui
EOF
chmod +x "$LAUNCHER"

if ! "$VENV/bin/python" -c "import tkinter" >/dev/null 2>&1; then
  echo ""
  echo "  提示：这个 Python 没有 tkinter，窗口打不开。"
  echo "  建议改用 python.org 的安装包（自带 Tk）重新安装。"
fi

echo ""
echo "  安装完成。桌面上出现了「B站视频、音频提取.command」，双击它打开窗口。"
echo "  用法：在 B 站复制视频链接，再双击桌面图标即可。"
echo ""
read -r -p "  按回车关闭" _
