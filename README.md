# idle-share-v2

闲置物品分享平台 —— 从零重建项目。

## 状态

功能已覆盖：物品发布/浏览/管理（编辑、下架、删除、图片上传）、交换（以物易物，需指定交换物）与成交（直接申领）请求、交易状态流转、站内通知与请求级协商对话、个人中心、评价与信任；提供 Web 页面与 `/api` JSON 接口。

页面写操作与个人页面要求登录（没有 guest 账号）；物品管理、请求操作与协商线程按角色鉴权（见 `docs/requirements/08-access-control.md`、`docs/requirements/04-notifications.md`）。

定位为单机原型 / 演示：数据存储为 SQLite 单进程。PostgreSQL、gunicorn、多实例与数据搬家方向已冻结（相关代码、脚本与 CI job 保留，不再投入），见 CLAUDE.md「当前状态」。

## 工作方式

本项目由 Claude 自主推进：需求 → 设计 → 实现 → 验证 → 提交。
规范见 [CLAUDE.md](CLAUDE.md)。

## 目录

- `docs/requirements/` — 需求文档
- `docs/adr/` — 架构决策记录（ADR）
- `docs/specs/` — 规范契约（数据模型、API 契约、认证设计等）
- `docs/guides/` — 使用与部署指南
- `docs/audits/` — 验收覆盖审计
- `app/` — 应用代码（Flask 应用：auth / items / requests / trades / notifications / messages / me / reviews / web）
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

## 本地演示

```bash
# 生成演示数据（落在 /tmp，不污染仓库；--reset 可重复重建）
.venv/bin/python scripts/seed_demo_data.py \
    --db /tmp/idle-share-demo.db \
    --uploads /tmp/idle-share-demo-uploads --reset

# 启动并打开 http://127.0.0.1:5001/
IDLE_SHARE_DB=/tmp/idle-share-demo.db \
IDLE_SHARE_UPLOAD_DIR=/tmp/idle-share-demo-uploads \
.venv/bin/python app.py
```

演示账号 `linxiao` / `chenmo` / `suqing`，密码统一 `demo1234`。
完整走查脚本、页面地图与自动化验证命令见
[docs/guides/18-local-demo-and-test-guide.md](docs/guides/18-local-demo-and-test-guide.md)。

## 协作开发

多智能体并行推进规范见 [CONTRIBUTING.md](CONTRIBUTING.md)（分支 / PR / 文件所有权 / 验收门禁）
与 `CLAUDE.md` §3.1；PR 模板见 `.github/PULL_REQUEST_TEMPLATE.md`。

```bash
git checkout -b feature/<scope>-<简述>   # 一任务一分支
# ... 实现 + 验证 ...
git push -u origin feature/<scope>-<简述>
# 开 PR，等 test 与 postgres-e2e 两个 job 通过后合入 main
```

## 一键验收

以下三条命令均须全绿：

- `.venv/bin/python -m pytest -q`
- `.venv/bin/flake8 app tests scripts`
- `.venv/bin/python scripts/smoke_e2e.py`
