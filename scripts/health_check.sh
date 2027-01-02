#!/bin/bash
set -uo pipefail

###############################################################################
# idle-share-v2 应用健康检查与自动重启（Mac/Linux 专用）
#
# 用途：cron / launchd 定时调用，确保 Flask 应用正常响应。
# 检查项：HTTP 200（首页可达）。
# 异常处理：按 PID 精确停止占用端口的旧进程，重新启动应用。
#
# 用法：
#   ./scripts/health_check.sh
#   或加入 crontab：*/30 * * * * /path/to/idle-share-v2/scripts/health_check.sh
#
# 环境变量（可选）：
#   IDLE_SHARE_DB         数据库路径，默认 ./idle_share.db
#   IDLE_SHARE_UPLOAD_DIR 上传目录，默认 ./uploads
#   IDLE_SHARE_HOST       监听地址，默认 127.0.0.1
#   IDLE_SHARE_PORT       监听端口，默认 5001
###############################################################################

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

VENV=".venv/bin/python"
HOST="${IDLE_SHARE_HOST:-127.0.0.1}"
PORT="${IDLE_SHARE_PORT:-5001}"
BASE_URL="http://${HOST}:${PORT}"
DB="${IDLE_SHARE_DB:-$REPO_ROOT/idle_share.db}"
UPLOADS="${IDLE_SHARE_UPLOAD_DIR:-$REPO_ROOT/uploads}"
LOG_FILE="/tmp/idle-share-health-$(date +%Y%m%d).log"

echo "[$(date '+%Y-%m-%d %H:%M:%S')] 健康检查开始（$BASE_URL）" >> "$LOG_FILE"

# 1. 检查 HTTP 响应
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 "$BASE_URL/" 2>/dev/null || echo "000")

if [ "$HTTP_CODE" = "200" ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 应用正常，HTTP $HTTP_CODE" >> "$LOG_FILE"
    exit 0
fi

echo "[$(date '+%Y-%m-%d %H:%M:%S')] 应用异常，HTTP $HTTP_CODE，准备重启" >> "$LOG_FILE"

# 2. 按 PID 精确停止占用端口的旧进程（禁止批量杀 python.exe，误伤路由守护进程）
PID=$(lsof -ti tcp:"$PORT" 2>/dev/null || true)
if [ -n "$PID" ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 停止旧进程 PID=$PID" >> "$LOG_FILE"
    kill "$PID" 2>/dev/null || true
    sleep 2
    # 强制确认释放
    if kill -0 "$PID" 2>/dev/null; then
        kill -9 "$PID" 2>/dev/null || true
    fi
else
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 未检测到占用 $PORT 的进程" >> "$LOG_FILE"
fi

# 3. 重新启动应用
echo "[$(date '+%Y-%m-%d %H:%M:%S')] 启动新应用实例" >> "$LOG_FILE"
IDLE_SHARE_DB="$DB" IDLE_SHARE_UPLOAD_DIR="$UPLOADS" \
    IDLE_SHARE_HOST="$HOST" IDLE_SHARE_PORT="$PORT" \
    nohup "$VENV" app.py > /tmp/idle-share-app.log 2>&1 &

sleep 5

# 4. 验证重启后是否正常
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 "$BASE_URL/" 2>/dev/null || echo "000")
if [ "$HTTP_CODE" = "200" ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 重启成功，HTTP $HTTP_CODE" >> "$LOG_FILE"
    exit 0
else
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 重启失败，HTTP $HTTP_CODE，请人工介入" >> "$LOG_FILE"
    exit 1
fi
