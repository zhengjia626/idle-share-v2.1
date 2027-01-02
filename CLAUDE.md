# idle-share-v2 — 项目工作规范

> 工作模式：**Claude 自主推进**（不设 WorkBuddy 协同派单，无派单信封、无决策门、无 wrapper 证据链）；
> 需要多智能体并行时切换为 **GitHub PR 模式**，见 §3.1 与 `CONTRIBUTING.md`。
> 本文件是项目唯一规范来源；Claude Code 在任意子目录启动都会向上查找到本文件。

## 1. 仓库定位

- 这是**从零重建**的项目：闲置物品分享平台。旧的 `idle-share-mvp` 仅作功能参考，**不迁移其代码、不沿用其目录结构、不继承其历史约定**。
- 本仓库是**标准单应用仓库**，不是多角色 × 多 Sprint 的文档混合仓库。
- Git 根即本目录。所有 git 操作在本仓库内执行。

## 2. 目录结构

```
.
├── CLAUDE.md              # 本文件
├── README.md              # 项目说明
├── CONTRIBUTING.md        # 协作规范（分支 / PR / 文件所有权 / 验收门禁）
├── .gitignore
├── .github/
│   ├── workflows/ci.yml   # CI（flake8 + pytest、postgres-e2e）
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── CODEOWNERS
├── app.py                 # 启动入口（跨机绑定 / Basic Auth 配置）
├── requirements.txt
├── app/                   # 应用代码（Flask 蓝图：auth / items / requests / trades / notifications / messages / me / reviews / web）
├── templates/             # Jinja2 模板
├── static/                # 静态资源
├── scripts/               # 端到端冒烟脚本、演示数据种子脚本
├── docs/
│   ├── requirements/      # 需求文档（SRS / 用户故事 / 验收标准）
│   ├── adr/               # 架构决策记录（ADR）
│   ├── specs/             # 规范契约（数据模型 / API 契约 / 认证 / 访问控制 / 交换语义 / 协商线程）
│   ├── guides/            # 使用与部署指南
│   └── audits/            # 验收覆盖审计
└── tests/                 # 测试
```

- **需求与设计文档先于代码产出**：任何实现前，先在 `docs/requirements/` 或 `docs/` 下的设计目录（`docs/adr/`、`docs/specs/`、`docs/guides/`、`docs/audits/`）落盘对应文档。
- 运行时产物（数据库、上传文件、缓存）不得入库。

## 3. 工作流（自主闭环）

Claude 独立完成全流程，无需派单或审批：

1. 明确需求 → 写 `docs/requirements/` 文档（含可量化验收标准）。
2. 设计 → 写 `docs/` 下的设计目录文档（`docs/adr/`、`docs/specs/` 等，关键取舍记 ADR）。
3. 实现 → 仅修改 `app/**` 与 `tests/**`。
4. 验证 → 运行测试与 lint，确保全绿。
5. 自检 → `git status` + `git diff` 复核改动范围。
6. 提交 → `git commit`，消息格式 `type(scope): 描述`。
7. 遇到不可逆操作（删除历史 / 强制重置）→ 停下来向用户确认，不自行执行。
8. `git push` 推送到非 `main` 分支（`fix/*`、`feature/*`、`docs/*`）→ 免确认直接执行；推送 `main` 或带 `--force`/`-f` → 仍需向用户确认。
9. 启动本地预览服务 → 直接运行 `~/.claude/bin/idle-share-preview`（已免确认）；渲染 `/items/mine` 页面 HTML → 运行 `~/.claude/bin/idle-share-render-my-items`（已免确认）；其它临时 Python 检查脚本先写到 `/tmp/preview-*.py` 再执行 `.venv/bin/python /tmp/preview-*.py 2>&1`（已免确认）。不要在 Bash 命令里写 `&` 后台符、`&>/tmp/app.log`，或含 `#` 注释的多行 `python -c`（Claude Code 2.1.358 会对这几类强制弹确认，allow 规则也无法绕过）。
10. 关闭 issue 并附说明 → 先用 Write 工具把说明写到 `/tmp/issue<N>-comment.md`，再执行 `gh issue comment <N> --body-file /tmp/issue<N>-comment.md` 与 `gh issue close <N>`（均已免确认）；不要用 heredoc 或 `"$(cat ...)"` 拼 Bash 命令（反引号/命令替换会触发强制确认）。

### 3.1 多智能体并行模式（GitHub PR）

当同一仓库需要多个 agent 同时推进时，改用「一任务一分支一 PR」：

1. **分支**：从 `main` 切 `feature/<scope>-<简述>`；禁止直推 `main`。
2. **文档先行不变**：实现前先落盘 `docs/requirements/` 或 `docs/` 下的设计目录文档，PR 需引用对应章节。
3. **文件所有权**：同一文件同一时间只允许一名 agent 改动；分工表与合并顺序见 `CONTRIBUTING.md` §4。
   高危热点：`app/web.py`（页面路由集中，约 970 行）、`app/db.py`（schema）、`templates/*`。
4. **改表结构**：由一名 agent 串行处理 `app/db.py`，其余 agent 不得并行改动 schema。
5. **本地隔离**：每人用独立数据库（`IDLE_SHARE_DB=/tmp/idle-share-$USER.db`），避免争用同一 SQLite 文件。Windows 上 Python 不识别 Git Bash 的 `/tmp`，请改用相对路径或 Windows 路径（见 `docs/guides/18-local-demo-and-test-guide.md` §3.5）。
6. **验收证据**：PR 必须贴 `pytest` / `flake8` / `smoke_e2e.py` 实际输出（模板见 `.github/PULL_REQUEST_TEMPLATE.md`）。
7. **合并门禁**：`main` 分支保护要求 `test` 与 `postgres-e2e` 两个 CI job 通过。
8. **推送**：推送到 `fix/*`、`feature/*`、`docs/*` 分支免确认直接执行（见 §3 步骤 8）；推送 `main` 或使用 `--force`/`-f` 前仍需向用户确认。受沙箱限制时 `~/.ssh` 私钥不可读，`git push` 会失败 → 需在有凭据的终端推送或先关闭沙箱；Windows 本机 `origin` 为 HTTPS，凭据由 Git Credential Manager 管理，自动化会话弹不出授权窗口 → 需先由用户在交互式终端推送一次或执行 `git credential-manager github login`。详见 `CONTRIBUTING.md` §7。

## 4. 技术约定

- 技术栈：由设计阶段确定并写入 `docs/` 下的设计目录（`docs/adr/`、`docs/specs/` 等），确定前不要假设。
- Python 解释器：使用仓库内 `.venv/bin/python`（创建后固定绝对路径），禁止系统 `python3`（缺依赖、版本不一致）。当前要求 Python 3.12+（见 `docs/adr/00-tech-stack.md`）。
- CI：`.github/workflows/ci.yml`（push / PR 触发，flake8 + pytest）。
- 停止本项目进程时**按 PID 精确停止**（`netstat -ano | findstr :5001` → `taskkill //PID <pid> //F`）；**禁止** `taskkill //F //IM python.exe` 之类批量杀进程——会误杀本机其它以 Python 运行的守护进程（本项目曾因此误杀 `claude-router`，见 `docs/guides/19-claude-model-routing-guide.md` §7.1）。

## 5. 验收口径（每轮提交前自检）

- 测试全绿，无 skipped 遗漏、无失败。
- lint 无新增错误。
- 需求文档中的验收标准逐条可验证并有对应测试。
- 无临时文件误入提交（`.env`、`*.db`、`__pycache__/`、`uploads/` 等）。

## 6. 当前状态

- 定位：**单机原型 / 演示**。数据存储为 SQLite 单进程（`python app.py`），不面向多实例部署。
- 冻结方向：PostgreSQL、gunicorn、多实例部署、SQLite → PostgreSQL 数据搬家。现有相关代码、脚本、测试与 CI job 保留但只做维持，不再投入；双后端兼容层停止演进。
- 阶段：需求与设计已落盘（`docs/requirements/`、`docs/adr/`、`docs/specs/`、`docs/guides/`、`docs/audits/`）。已实现：物品发布/浏览/管理（含图片上传）、交换（以物易物）与成交（直接申领）请求、交易状态流转、站内通知与请求级协商对话、个人中心、评价与信任。页面写操作与个人页面要求登录，没有 guest 账号；交易完成由任一参与方确认。
- 下一步：按单机演示需要继续打磨体验；不做多实例与 PostgreSQL 演进。
