# idle-share-v2

闲置物品分享平台 —— 从零重建项目。

## 状态

功能已覆盖：物品发布/浏览/管理（编辑、下架、删除、图片上传）、交换与成交请求、交易状态流转、站内通知、个人中心、评价与信任；提供 Web 页面与 `/api` JSON 接口。物品管理与请求操作按角色鉴权（见 `docs/requirements/08-access-control.md`）。

数据存储默认 SQLite，可通过 `IDLE_SHARE_DB` 环境变量指向 PostgreSQL DSN
（`postgresql://` / `postgres://`），并可用
`scripts/migrate_sqlite_to_postgres.py` 完成 SQLite → PostgreSQL 数据搬家。
CI 含 `postgres-e2e` job，用 `scripts/pg_e2e_smoke.py` 走完整搬家与 PG 后端冒烟。

## 工作方式

本项目由 Claude 自主推进：需求 → 设计 → 实现 → 验证 → 提交。
规范见 [CLAUDE.md](CLAUDE.md)。

## 目录

- `docs/requirements/` — 需求文档
- `docs/design/` — 设计文档与 ADR
- `app/` — 应用代码（Flask 应用：auth / items / requests / trades / notifications / me / reviews / web）
- `templates/` — Jinja2 模板
- `static/` — 静态资源
- `tests/` — 测试（pytest；`scripts/smoke_e2e.py` 为端到端冒烟）

## 旧项目

`~/agent-work/sites/idle-share-mvp` 保留作功能参考，不迁移代码。

## 跨机访问

通过环境变量配置绑定地址与可选 Basic Auth：

- `IDLE_SHARE_HOST`：绑定 host，默认 `127.0.0.1`。
- `IDLE_SHARE_PORT`：绑定端口，默认 `5001`。
- `IDLE_SHARE_TOKEN_FILE`：可选；设置后启用 Basic Auth 保护所有路由（包括 API 与页面）。文件第一行为密码（strip 后）。
- `IDLE_SHARE_USER`：Basic Auth 用户名，默认 `idle`。
- `IDLE_SHARE_COOKIE_SECURE`：可选；设为 `1` 时登录 Cookie 带 `Secure` 标志（HTTPS 部署时开启）。

示例启动命令：

```bash
IDLE_SHARE_HOST=0.0.0.0 IDLE_SHARE_PORT=5001 IDLE_SHARE_TOKEN_FILE=/path/to/token IDLE_SHARE_USER=idle python app.py
```

token 文件内容（第一行为密码）：

```
idle-share-secret
```

未设置 `IDLE_SHARE_TOKEN_FILE` 时行为与本地运行完全一致（不启用 Basic Auth）。

## 生产部署

生产环境使用 gunicorn（工厂语法）：

```bash
IDLE_SHARE_DB=postgresql://user:pass@db-host:5432/idle_share \
IDLE_SHARE_UPLOAD_DIR=/var/lib/idle-share/uploads \
.venv/bin/gunicorn "app:create_app()" -w 4 -b 0.0.0.0:5001 --access-logfile -
```

多实例注意：数据库必须为 PostgreSQL；上传目录需共享卷；Basic Auth 密钥文件各实例一致；HTTPS 下加 `IDLE_SHARE_COOKIE_SECURE=1`。详见 `docs/design/14-wsgi-deployment.md`。

## 一键验收

- `.venv/bin/python -m pytest -q` → 240 passed
- `.venv/bin/flake8 app tests scripts` → 零报错
- `.venv/bin/python scripts/smoke_e2e.py` → SMOKE PASSED (8 checks)
