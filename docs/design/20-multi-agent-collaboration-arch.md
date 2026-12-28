# 20-multi-agent-collaboration-arch — 多智能体协同开发架构

> 关联规范：`CLAUDE.md` §3（工作流）与 §3.1（多智能体并行模式）、`CONTRIBUTING.md`（分支/PR/文件所有权/验收门禁）。
> 状态：规划中（待首批并行任务验证）。

本文档定义 idle-share-v2 的**多智能体（multi-agent）协同开发架构**：在保持“单应用仓库、SQLite 单机演示、文档先行、CI 门禁”不变的前提下，把若干 Claude 代理按业务线拆解为并行工作单元，并给出分支、文件所有权、热点串行化、合并顺序、CI 验收、代理交接与推送授权的完整规则。

## 1. 问题

当前由单个 Claude 自主推进全流程（需求→设计→实现→验证→提交），工作简单但串行。当需要多个 agent 同时推进不同功能时，会出现：

- 同一文件并行改写导致 PR 冲突（尤其是 `app/web.py` 集中页面路由、`app/db.py` schema 层、`templates/*`）；
- 表结构变更缺乏串行化协调，不同 agent 独立改 `app/db.py` 的 `SCHEMA` 与补列逻辑易覆盖；
- 合并顺序不确定，下游业务线可能基于尚未合并的 schema 改动开发，反复 rebase；
- 本地多 agent 争用同一 SQLite 文件，测试与演示数据互相污染；
- 推送/合并缺乏明确的不可逆操作确认点，沙箱环境下 `~/.ssh` 私钥不可读导致 `git push` 失败的处理不统一。

## 2. 决策

采用 **GitHub PR 模式（“一任务一分支一 PR”）** 的多智能体协同架构，由 `main` 分支保护与两个 required CI job（`test`、`postgres-e2e`）作为合并门禁。各 agent 之间通过 PR 评审与合并顺序解耦，不通过共享工作目录或共享数据库协作。

### 核心决策

| 决策项 | 决策值 | 理由 |
|---|---|---|
| 并发模式 | 多 agent × 独立分支 × 独立 PR | 与 `CONTRIBUTING.md` §1 一致，禁止直推 `main` |
| 文件所有权 | 按业务线划分，同一文件同一时间仅一名 agent | `CONTRIBUTING.md` §4；降低冲突与覆盖风险 |
| 热点文件串行化 | `app/web.py` 同期单 agent；`app/db.py` schema 由基础设施线统一串行处理 | `CLAUDE.md` §3.1 第4点；`CONTRIBUTING.md` 高危热点 |
| 合并顺序 | `app/db.py`/迁移 → `app/<蓝图>.py` → `templates/` → `tests/` → `docs/` | `CONTRIBUTING.md` §4；先底层后上层 |
| 数据库隔离 | 每 agent 独立 `IDLE_SHARE_DB=/tmp/idle-share-$USER.db` | `CONTRIBUTING.md` §5，避免 SQLite 文件争用 |
| CI 门禁 | PR 合入前 `test` 与 `postgres-e2e` 均须通过 | `CONTRIBUTING.md` §3；`.github/workflows/ci.yml` |
| PR 证据 | 贴 `pytest` / `flake8` / `smoke_e2e.py` 实际输出 | `CLAUDE.md` §3.1 第6点，PR 模板已包含 |
| 推送授权 | `git push` 属不可逆操作，执行前须用户确认；沙箱中由有凭据终端推送 | `CLAUDE.md` §3 第7点，`CONTRIBUTING.md` §7 |

## 3. 代理角色与文件所有权

五条开发线与对应 agent 职责（与 `CONTRIBUTING.md` §4 对齐）：

| 线 | agent 职责 | 负责文件 | 负责测试 |
|---|---|---|---|
| 物品线 | 物品发布/浏览/管理、图片上传、登录注册鉴权 | `app/items.py`、`app/auth.py` | `test_items.py`、`test_auth*.py` |
| 协商线 | 交换/成交请求、请求级协商对话、站内通知 | `app/requests.py`、`app/messages.py`、`app/notifications.py` | `test_requests.py`、`test_negotiation.py`、`test_notifications.py` |
| 交易线 | 交易状态流转、直接申领成交、个人中心、评价 | `app/trade.py`、`app/reviews.py`、`app/me.py` | `test_trades.py`、`test_reviews.py`、`test_me.py` |
| 页面线 | 服务端渲染页面路由与模板 | `app/web.py`、`templates/*` | `test_web*.py`、`test_list_page_access.py` |
| 基础设施线 | schema/连接层、配置、脚本、CI、测试骨架 | `app/db.py`、`app/config.py`、`app/__init__.py`、`scripts/*`、`.github/*` | `test_db_lifecycle.py`、`test_schema_init.py`、其余通用测试 |

**共有/热点文件特殊规则：**

- `app/web.py`：页面路由集中（约 950 行），**同一时间段仅允许一名页面线 agent 改动**。新增页面优先抽到新蓝图文件，避免持续在 `web.py` 内累加。
- `app/db.py`：schema 与连接层。**表结构变更必须串行**，由基础设施线 agent 统一处理；其余 agent 不得并行改动 schema。
- `templates/*`：同一模板文件同期仅一名 agent 改动。
- `app/__init__.py`、`app/config.py`、`.github/*`、`scripts/*`：由基础设施线 agent 统一维护。

## 4. 并发与冲突控制

1. **分支**：每个 agent 任务从 `main` 切出 `feature/<scope>-<简述>`（物品线用 `feat/items-…`、协商线用 `feat/negotiation-…` 等 scope 前缀，可与 `fix/`、`docs/`、`chore/` 混用），禁止直推 `main`。
2. **文件互斥**：同一文件在同一时间只允许一名 agent 改动；跨 agent 触及同一文件的，后到者需在前者 PR 合并后重新拉取 `main` 并 rebase 基准分支。
3. **CI concurrency**：`.github/workflows/ci.yml` 的 `concurrency` 组已按分支取消旧运行，避免 CI 额度重复消耗。
4. **跨线依赖**：若业务线依赖基础设施线的 schema 变更（如新增列、新表），必须等基础设施线的 PR 先合入 `main`，再以其为基准开发；禁止“基于未合并分支继续累加”。

## 5. 合并顺序（冲突时按此顺序处理）

```
app/db.py / 迁移 → app/<蓝图>.py → templates/ → tests/ → docs/
```

合并时，上游线（基础设施 → 业务线 → 页面线 → 测试 → 文档）优先；下游线在上游合并后及时 rebase，保持与 `main` 一致。

## 6. CI 门禁与每个 PR 的验收

每个 PR 必须在合入前全绿：

```bash
.venv/bin/python -m pytest -q                  # 全部 passed，无 skipped 遗漏
.venv/bin/python -m flake8 app tests scripts   # 无输出
.venv/bin/python scripts/smoke_e2e.py           # SMOKE PASSED
```

CI（`.github/workflows/ci.yml`）的 `test` 与 `postgres-e2e` 两个 job 设为 `main` 的 required checks，两者通过后才允许合并。

PR 内容必须包含（见 `.github/PULL_REQUEST_TEMPLATE.md`）：

- 变更类型（feat/fix/docs/test/chore）与关联文档（需求/设计章节，或无变更原因）；
- 影响范围：是否触及 `app/web.py`、`app/db.py`、`templates/*`、数据库结构；
- 测试证据：粘贴上述三条命令的实际输出；
- 验收标准对照：逐条列出覆盖的验收标准与对应测试用例名；
- 风险与回滚：可能影响的既有行为与回滚手段（`git revert <sha>`）。

## 7. 代理交接协议（handoff）

多 agent 并行时的依赖交付按以下协议：

1. **完成与合并**：agent 完成任务后在其 feature 分支上跑完三条验收命令，开 PR，等 `test` + `postgres-e2e` 通过后合入 `main`。
2. **下游重基**：依赖该改动的其他 agent（例如协商线依赖基础设施线新增的 `Message`/`AuthToken` 列）在合并后立即 `git checkout main && git pull && git rebase` 其 feature 分支，消除冲突。
3. **热点让行**：页面线 agent 在改动 `app/web.py` 前，先确认无其他 agent 的 `web.py` PR 处于 open 状态；如有，等其合并后再切分支。
4. **文档同步**：任何改变接口契约、模板、权限或数据库结构的改动，须同步更新 `docs/requirements/` 或 `docs/design/`，并在 PR 的「关联文档」中引用。

## 8. 权限、沙箱与不可逆操作

- `git push`、`git rebase` 改写历史、删除分支均属不可逆操作，执行前须向用户确认（CLAUDE.md §3 第7点）。
- 受安全沙箱限制时 `~/.ssh` 私钥不可读，`git push` 会失败：此时由具备凭据的终端执行推送，或临时关闭沙箱（CONTRIBUTING.md §7）。
- 严禁 `--no-verify` 跳过钩子、严禁改写他人提交历史、严禁在 PR 中夹带无关格式化改动（CONTRIBUTING.md §8）。
- 本地运行应用时使用独立数据库，避免污染仓库级 `idle_share.db`（CONTRIBUTING.md §5、§6）。

## 9. 文件改动清单（本 ADR）

- `docs/design/20-multi-agent-collaboration-arch.md`（新增，本架构说明）

本 ADR 不改动任何代码、模板、测试或 CI 配置；如后续经首批并行任务验证需要调整 `CONTRIBUTING.md` §4 的分工表或 `.github/workflows/ci.yml`，另起 PR 并在此 ADR 追记变更。

## 10. 验收

- 本文档与 `CLAUDE.md` §3.1、`CONTRIBUTING.md` §1–§8 无冲突、互为补充；
- 五线分工与 `CONTRIBUTING.md` §4 文件所有权表一一对应；
- 合并顺序、热点串行化、本地 DB 隔离、CI 双门禁均已落到可执行的命令与检查点；
- 代理交接协议给出了跨 agent 依赖的 rebase 与合并先后规则。

下一步：按本架构启动首批并行任务时，各 agent 在开 PR 前先落盘对应 `docs/requirements/` 或 `docs/design/` 文档（文档先行不变），并在 PR 中引用本章节与对应需求章节。