#!/bin/bash
set -euo pipefail

###############################################################################
# idle-share-v2 每日备份（Mac/Linux 专用）
#
# 用途：备份 SQLite 数据库与上传目录，保留最近 N 天（默认 7 天）。
# 用法：scripts/backup_sqlite.sh
#
# 环境变量（可选）：
#   IDLE_SHARE_BACKUP_DIR      备份目录，默认 $HOME/backups/idle-share
#   IDLE_SHARE_RETENTION_DAYS  保留天数，默认 7
###############################################################################

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BACKUP_DIR="${IDLE_SHARE_BACKUP_DIR:-$HOME/backups/idle-share}"
DAYS="${IDLE_SHARE_RETENTION_DAYS:-7}"
STAMP="$(date +%F)"
LOG_FILE="/tmp/idle-share-backup-$(date +%Y%m%d).log"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG_FILE"; }

mkdir -p "$BACKUP_DIR"

DB="$REPO_ROOT/idle_share.db"
if [ -f "$DB" ]; then
  if command -v sqlite3 >/dev/null 2>&1; then
    sqlite3 "$DB" ".backup '$BACKUP_DIR/idle_share-$STAMP.db'"
  else
    cp "$DB" "$BACKUP_DIR/idle_share-$STAMP.db"
  fi
  log "数据库已备份：idle_share-$STAMP.db"
else
  log "未找到 $DB，跳过数据库备份"
fi

UPLOADS="$REPO_ROOT/uploads"
if [ -d "$UPLOADS" ]; then
  tar -czf "$BACKUP_DIR/uploads-$STAMP.tar.gz" -C "$REPO_ROOT" uploads
  log "上传目录已备份：uploads-$STAMP.tar.gz"
else
  log "未找到 $UPLOADS，跳过上传目录备份"
fi

find "$BACKUP_DIR" -type f -name 'idle_share-*.db' -mtime +"$DAYS" -delete
find "$BACKUP_DIR" -type f -name 'uploads-*.tar.gz' -mtime +"$DAYS" -delete
log "已清理超过 $DAYS 天的旧备份"
