# 指南：Mac mini 常态化任务（idle-share-v2）

> 适用对象：维护 Mac mini（`~/agent-work/sites/idle-share-v2`）上长期运行的定时任务的人。
> 关联文档：`docs/guides/18-local-demo-and-test-guide.md`、`docs/guides/19-claude-model-routing-guide.md`。

## 1. 定位

Mac mini 不关机，用它做**纯脚本**的常态化任务（不依赖 Claude，Windows 关机照常跑）：

| 任务 | 脚本 | 频率 | 日志 |
|---|---|---|---|
| 健康检查 + 自动重启 | `scripts/health_check.sh` | 每 30 分钟 | `/tmp/idle-share-health-<date>.log` |
| 全量测试（含 flake8 + pytest + 可选 PG e2e） | `scripts/run_full_test_suite.sh` | 每天 03:00 | `/tmp/idle-share-test-*.log` |
| 每日备份（SQLite + uploads，保留 7 天） | `scripts/backup_sqlite.sh` | 每天 03:30 | `/tmp/idle-share-backup-<date>.log` |
| 每周演示数据重建 | `scripts/reset_demo_data.sh` | 每周日 04:00 | `/tmp/idle-share-reset-<date>.log` |
| 浏览器 E2E 冒烟（Playwright 无头） | `scripts/run_browser_e2e.sh` | 每周日 04:30 | `/tmp/idle-share-browser-<date>.log` |
| 清理 7 天前日志 / `__pycache__` | `scripts/cleanup_logs.sh` | 每周日 05:00 | `/tmp/idle-share-cleanup-<date>.log` |

## 2. crontab

```cron
*/30 * * * * /Users/zhangzhengjia/agent-work/sites/idle-share-v2/scripts/health_check.sh >> /tmp/idle-share-health-cron.log 2>&1
0 3 * * *    /Users/zhangzhengjia/agent-work/sites/idle-share-v2/scripts/run_full_test_suite.sh >> /tmp/idle-share-test-cron.log 2>&1
30 3 * * *   /Users/zhangzhengjia/agent-work/sites/idle-share-v2/scripts/backup_sqlite.sh >> /tmp/idle-share-backup-cron.log 2>&1
0 4 * * 0    /Users/zhangzhengjia/agent-work/sites/idle-share-v2/scripts/reset_demo_data.sh >> /tmp/idle-share-reset-cron.log 2>&1
30 4 * * 0   /Users/zhangzhengjia/agent-work/sites/idle-share-v2/scripts/run_browser_e2e.sh >> /tmp/idle-share-browser-cron.log 2>&1
0 5 * * 0    /Users/zhangzhengjia/agent-work/sites/idle-share-v2/scripts/cleanup_logs.sh >> /tmp/idle-share-cleanup-cron.log 2>&1
```

安装/更新：`crontab -e` 或 `crontab <file>`。查看：`crontab -l`。

## 3. 前置条件

- Mac mini 不休眠：`pmset -g | grep sleep` 应为 `sleep 0`。
- 脚本可执行：`chmod +x scripts/*.sh`。
- 浏览器 E2E 需要一次性安装：
  ```bash
  .venv/bin/pip install playwright
  .venv/bin/playwright install chromium
  ```
  （未安装时 `e2e_browser_smoke.py` 会打印 `SKIP: playwright 未安装` 并返回 0，不阻断。）
- 备份目录默认 `~/backups/idle-share`，可用 `IDLE_SHARE_BACKUP_DIR` 覆盖；保留天数用
  `IDLE_SHARE_RETENTION_DAYS`（默认 7）。
- 站点须监听 `127.0.0.1:5001`（浏览器 E2E 默认 `IDLE_SHARE_BASE_URL`）。

## 4. 手动执行与排查

```bash
cd ~/agent-work/sites/idle-share-v2
./scripts/health_check.sh        # 服务挂了会自动拉起
./scripts/backup_sqlite.sh       # 立即备份
./scripts/reset_demo_data.sh     # 重建演示数据
./scripts/run_browser_e2e.sh     # 浏览器冒烟
./scripts/cleanup_logs.sh        # 清理旧日志
tail -5 /tmp/idle-share-health-$(date +%Y%m%d).log
```

常见问题：

| 现象 | 处理 |
|---|---|
| cron 不执行 | `ps aux \| grep cron` 看守护进程；确认 `crontab -l` 有内容；查 `/tmp/idle-share-*-cron.log` |
| `git pull --ff-only` 失败 | Mac mini 工作区有未提交改动 → 提交或 stash 后重试 |
| 备份目录为空 | 确认 `idle_share.db` 存在（仓库根目录），或 `IDLE_SHARE_BACKUP_DIR` 指向正确 |
| 浏览器 E2E 失败 | 先确认 5001 服务存活（`health_check.sh`），再看 `/tmp/idle-share-browser-*.log` |
