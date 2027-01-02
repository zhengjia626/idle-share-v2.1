#!/bin/bash
set -euo pipefail

###############################################################################
# idle-share-v2 每周清理运行期垃圾（Mac/Linux 专用）
#
# 用途：删除 N 天前的 /tmp 下 idle-share-*.log、运行期目录与测试缓存。
# 用法：scripts/cleanup_logs.sh
#
# 环境变量（可选）：
#   IDLE_SHARE_LOG_RETENTION_DAYS  保留天数，默认 7
###############################################################################

DAYS="${IDLE_SHARE_LOG_RETENTION_DAYS:-7}"
LOG_FILE="/tmp/idle-share-cleanup-$(date +%Y%m%d).log"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG_FILE"; }

find /tmp -maxdepth 1 -type f -name 'idle-share-*.log' -mtime +"$DAYS" -delete 2>/dev/null || true
log "已清理超过 $DAYS 天的 /tmp/idle-share-*.log"

find /tmp -maxdepth 1 -type d -name 'idle-share-*' -mtime +"$DAYS" -exec rm -rf {} + 2>/dev/null || true
log "已清理超过 $DAYS 天的 /tmp/idle-share-* 目录"

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
find "$REPO_ROOT" -maxdepth 2 -type d -name '__pycache__' -mtime +"$DAYS" -exec rm -rf {} + 2>/dev/null || true
log "已清理超过 $DAYS 天的 __pycache__"
