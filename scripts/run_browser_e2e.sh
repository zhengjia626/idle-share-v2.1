#!/bin/bash
set -euo pipefail

###############################################################################
# idle-share-v2 浏览器 E2E 冒烟（Mac/Linux 专用）
#
# 用途：用无头 Chromium 跑 scripts/e2e_browser_smoke.py。
# 前提：本机已有 .venv，且已安装 playwright + chromium
#       （.venv/bin/pip install playwright && .venv/bin/playwright install chromium）
# 前提：站点已在 IDLE_SHARE_BASE_URL（默认 http://127.0.0.1:5001）运行
###############################################################################

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"
LOG_FILE="/tmp/idle-share-browser-$(date +%Y%m%d).log"

{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] 浏览器 E2E 冒烟开始"
  .venv/bin/python scripts/e2e_browser_smoke.py
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] 浏览器 E2E 冒烟结束"
} >> "$LOG_FILE" 2>&1
