# 贡献指南（idle-share-v2）

本项目由 **Claude 多智能体协同** 推进：每个任务一个分支、一个 PR，CI 全绿后合入 `main`。
规范来源是 [CLAUDE.md](CLAUDE.md)；本文件说明「怎么协作」。

## 1. 分支与提交

- 分支命名：`feature/<scope>-<简述>`、`fix/<scope>-<简述>`、`docs/<简述>`、`chore/<简述>`。
- **禁止直推 `main`**；所有变更走 PR。
- 提交信息遵循 Conventional Commits：`type(scope): 描述`
  （`feat` / `fix` / `docs` / `test` / `chore` / `refactor` / `perf`）。
- 一个 PR 只做一件事；标题写清「做了什么」，不要塞多个无关改动。

## 2. 文档先行（项目硬性规范）

任何实现前，先在 `docs/requirements/` 或 `docs/` 下的设计目录（`docs/adr/`、`docs/specs/`、`docs/guides/`、`docs/audits/`）落盘对应文档；PR 模板的
「关联文档」为必填项。模块范围见 `docs/requirements/00-overview.md`。

## 3. 验收门禁（每个 PR 必须全绿）

```bash
.venv/bin/python -m pytest -q                  # 全部 passed
.venv/bin/python -m flake8 app tests scripts   # 无输出
.venv/bin/python scripts/smoke_e2e.py           # SMOKE PASSED
```

CI（`.github/workflows/ci.yml`）跑 `test` 与 `postgres-e2e` 两个 job，
两者都被设为 **required checks** 后 `main` 才允许合并。

## 4. 文件所有权与并行规则

同一文件在同一时间只允许一名 agent 改动；按下面的自然分工切分：

| 线 | 负责文件 | 负责测试 |
|---|---|---|
| 物品线 | `app/items.py`、`app/auth.py` | `test_items.py`、`test_auth*.py` |
| 协商线 | `app/requests.py`、`app/messages.py`、`app/notifications.py` | `test_requests.py`、`test_negotiation.py`、`test_notifications.py` |
| 交易线 | `app/trade.py`、`app/reviews.py`、`app/me.py` | `test_trades.py`、`test_reviews.py`、`test_me.py` |
| 页面线 | `app/web.py`、`templates/*` | `test_web*.py`、`test_list_page_access.py` |
| 基础设施 | `app/db.py`、`app/config.py`、`app/basic_auth.py`、`app/errors.py`、`app/utils.py`、`app/__init__.py`、`scripts/*`、`.github/*` | `test_db_lifecycle.py`、`test_schema_init.py` |

合并顺序（冲突时按此顺序处理）：`app/db.py` / 迁移 → `app/<蓝图>.py` → `templates/` →
`tests/` → `docs/`。

**高危热点**

- `app/web.py`（约 970 行，集中了所有页面路由）：同期只允许一名 agent 改动；
  建议新增页面时优先抽到新的蓝图文件，而不是继续往里加。
- `app/db.py`（schema + 连接层）：需要改表结构时**串行合并**，由一名 agent 统一处理。
- `templates/*`：同一模板文件同期只允许一名 agent 改动。

### 当前占用登记

同一文件在同一时间只允许一名 agent 改动。动手前，在对应 PR/Issue 中声明你将改动的文件，合并后从本表移除。空表表示当前无并行占用：

| 文件/范围 | 占用者 | 关联 PR | 预计完成 |
|---|---|---|---|
|（空）| | | |

## 5. 数据库演进

- 当前定位是**单机 SQLite 单进程**，不引入 PostgreSQL（该方向已冻结，见 `CLAUDE.md`「当前状态」）。
- 表结构变更必须同时改 `app/db.py` 的 `SCHEMA` 与对应的补列逻辑，并新增/更新 schema 相关测试
  （`tests/test_schema_init.py`）。
- 本机跑应用请用**独立数据库**，避免多个 agent 争用同一个 SQLite 文件：

  ```bash
  IDLE_SHARE_DB=/tmp/idle-share-$USER.db IDLE_SHARE_UPLOAD_DIR=/tmp/idle-share-$USER-uploads \
  .venv/bin/python app.py
  ```

## 6. 本地演示与验收

演示数据生成、页面导览与完整走查脚本见
[docs/guides/18-local-demo-and-test-guide.md](docs/guides/18-local-demo-and-test-guide.md)。

```bash
.venv/bin/python scripts/seed_demo_data.py \
    --db /tmp/idle-share-demo.db \
    --uploads /tmp/idle-share-demo-uploads --reset
```

演示账号 `linxiao` / `chenmo` / `suqing`，密码统一 `demo1234`。

## 7. 推送注意

- 本机 `origin` 使用 **HTTPS**（`https://github.com/zhengjia626/idle-share-v2.1`），
  推送凭据由 Git Credential Manager 管理（`credential.helper=manager`）。
- 自动化会话（非交互终端）里授权窗口弹不出来，`git push` 会挂住等待认证；
  此时需由用户在交互式终端执行一次推送，或先登录一次凭据：
  `git credential-manager github login`，之后自动化会话即可正常推送。
- 本机**没有** GitHub 专用 SSH 密钥：`~/.ssh/id_ed25519` 只用于 gitea 主机，
  且未被 GitHub 授权（`git@github.com: Permission denied (publickey)`）。
  若要改用 SSH：把 `~/.ssh/id_ed25519.pub` 注册到 GitHub → Settings → SSH and GPG keys，
  再执行 `git remote set-url origin git@github.com:zhengjia626/idle-share-v2.1.git`。
- `git push` 属不可逆操作，遵循 `CLAUDE.md`：执行前先确认。

## 8. 禁止事项

- 不提交运行期产物（`*.db`、`uploads/`、`.pytest_cache/` 等，已由 `.gitignore` 覆盖）。
- 不绕过 CI、不 `--no-verify` 跳过钩子、不改写他人提交历史。
- 不在 PR 中夹带与本次任务无关的格式化改动。
