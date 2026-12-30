# ADR: 生产部署 —— WSGI 服务器

> **已冻结**：本方向（PostgreSQL / 多实例 / gunicorn / 数据搬家）不再投入，仅保留现有代码与 CI job 维持可用。项目定位见 CLAUDE.md「当前状态」。

## 背景

- 当前仅 `app.py` 的 `app.run()`（Flask 开发服务器），不适合生产。
- CLAUDE.md「下一步」包含多实例部署演进；前置条件已具备：令牌落库（`docs/specs/12-auth-session.md`）、PostgreSQL 兼容层（`docs/adr/13-postgres-compat.md`，真实 PG 冒烟见 CI `postgres-e2e` job）。
- gunicorn 以 `app:create_app()` 工厂方式启动时，每个 worker 进程各调用一次 `create_app()` → 各执行一次 schema 初始化；多个 worker 同时启动存在补列竞态。

## 决策

- **D-WSGI-1：生产服务器 = gunicorn**，以工厂语法启动：`gunicorn "app:create_app()"`；开发仍用 `python app.py`。
- **D-WSGI-2：gunicorn 固定版本加入 `requirements.txt`**（沿用单文件全量锁定）。
- **D-WSGI-3：启动参数由命令行与环境变量给出**，不在代码内硬编码：bind 取 `IDLE_SHARE_HOST` / `IDLE_SHARE_PORT`，workers 按 CPU/内存设定（建议 2–4 × 核数），开启 `--access-logfile -`。
- **D-WSGI-4：schema 初始化幂等且并发安全**：PostgreSQL 改用 `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`（不再先查 information_schema 再 ALTER）；SQLite 补列时容忍 `duplicate column name`（并发 worker 已先补上）。
- **D-WSGI-5：多实例约束（文档化）**：数据库必须为 PostgreSQL（SQLite 文件不支持多进程/多实例写入）；上传目录需共享卷（`IDLE_SHARE_UPLOAD_DIR`）或后续对象存储；Basic Auth 密钥文件各实例一致；HTTPS 下开启 `IDLE_SHARE_COOKIE_SECURE=1`。

## 备选方案

| 备选 | 决策与理由 |
| --- | --- |
| uWSGI | 配置复杂、依赖面大 |
| waitress | 纯 Python、Windows 友好；当前以 Linux/macOS 为主，gunicorn 生态更成熟 |
| Flask 内置服务器 | 仅开发用途 |
| 容器化（Docker / K8s） | 后续演进方向；本 ADR 只定 WSGI 服务器 |

## 启动示例

```bash
.venv/bin/pip install -r requirements.txt
IDLE_SHARE_DB=postgresql://user:pass@db-host:5432/idle_share \
IDLE_SHARE_UPLOAD_DIR=/var/lib/idle-share/uploads \
.venv/bin/gunicorn "app:create_app()" -w 4 -b 0.0.0.0:5001 --access-logfile -
```

按需叠加 Basic Auth（`IDLE_SHARE_TOKEN_FILE` / `IDLE_SHARE_USER`）与 `IDLE_SHARE_COOKIE_SECURE=1`。

## 验证

- 单测：PostgreSQL 初始化语句含 `ADD COLUMN IF NOT EXISTS`；SQLite 补列容忍重复列、其它错误照常抛出。
- 本地以 gunicorn 2 workers（SQLite 临时库）启动，实际请求首页与注册接口。
- 真实 PostgreSQL 端到端验证由 CI `postgres-e2e` job 覆盖（`postgres:16` + `scripts/pg_e2e_smoke.py`）；本机未单独起 PG 实跑，详见 `docs/adr/13-postgres-compat.md`。
