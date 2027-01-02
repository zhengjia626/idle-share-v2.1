#!/bin/bash
set -euo pipefail

###############################################################################
# idle-share-v2 每周重建演示数据（Mac/Linux 专用）
#
# 用途：清空并重新 seed 演示数据库（idle_share.db / uploads）。
# 用法：scripts/reset_demo_data.sh
###############################################################################

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"
LOG_FILE="/tmp/idle-share-reset-$(date +%Y%m%d).log"

{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] 开始重建演示数据"
  .venv/bin/python scripts/seed_demo_data.py \
    --db idle_share.db --uploads uploads --reset
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] 演示数据重建完成"
} >> "$LOG_FILE" 2>&1
