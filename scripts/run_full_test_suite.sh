#!/bin/bash
set -euo pipefail

###############################################################################
# idle-share-v2 完整测试套件（Mac/Linux 专用）
#
# 用途：夜间自动运行，或 PR 合并后手动触发，在 Mac mini 上做完整回归。
# 前提：本机已安装 Python 3.12+ 并建立 .venv；PostgreSQL 可选，缺省时跳过 PG e2e。
#
# 用法：
#   ./scripts/run_full_test_suite.sh
#
# 输出：
#   全部通过 -> exit 0
#   任意失败 -> exit 非零，并保留日志到 /tmp/idle-share-full-test-*.log
###############################################################################

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

VENV=".venv/bin/python"
LOG_FILE="/tmp/idle-share-full-test-$(date +%Y%m%d-%H%M%S).log"

echo "=============================================="
echo "idle-share-v2 全量测试套件"
echo "开始时间：$(date)"
echo "仓库：$REPO_ROOT"
echo "日志：$LOG_FILE"
echo "=============================================="

# 1. 同步主分支代码（确保基于最新 main）
echo "[1/5] 同步主分支代码..."
git pull --ff-only origin main

# 2. 安装/更新 Python 依赖
echo "[2/5] 安装 Python 依赖..."
"$VENV" -m pip install -r requirements.txt

# 3. 代码风格检查
echo "[3/5] 运行 flake8..."
"$VENV" -m flake8 app tests scripts
echo "flake8 通过（无输出即通过）"

# 4. 运行完整测试（含 PostgreSQL 兼容测试）
echo "[4/5] 运行 pytest（全部测试）..."
"$VENV" -m pytest -q

# 5. PostgreSQL 端到端冒烟（如果本机 PostgreSQL 可用）
echo "[5/5] 检查 PostgreSQL 端到端冒烟..."
if pg_isready -q 2>/dev/null; then
    echo "检测到 PostgreSQL 服务，运行 pg_e2e_smoke.py..."
    "$VENV" scripts/pg_e2e_smoke.py "postgresql://postgres:postgres@localhost:5432/idle_share_test"
    echo "PG E2E 通过"
else
    echo "跳过 PG E2E：PostgreSQL 服务未运行（可选，不阻断）"
fi

echo "=============================================="
echo "全量测试套件完成：$(date)"
echo "=============================================="
