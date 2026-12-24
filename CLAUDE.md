# idle-share-v2 — 项目工作规范

> 工作模式：**Claude 自主推进**（不设 WorkBuddy 协同派单，无派单信封、无决策门、无 wrapper 证据链）。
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
├── .gitignore
├── .github/workflows/ci.yml  # CI（flake8 + pytest）
├── app.py                 # 启动入口（跨机绑定 / Basic Auth 配置）
├── requirements.txt
├── app/                   # 应用代码（Flask 蓝图：auth / items / requests / trades / notifications / messages / me / reviews / web）
├── templates/             # Jinja2 模板
├── static/                # 静态资源
├── scripts/               # 端到端冒烟脚本
├── docs/
│   ├── requirements/      # 需求文档（SRS / 用户故事 / 验收标准）
│   └── design/            # 设计文档（ADR / API 契约 / 数据模型）
└── tests/                 # 测试
```

- **需求与设计文档先于代码产出**：任何实现前，先在 `docs/requirements/` 或 `docs/design/` 落盘对应文档。
- 运行时产物（数据库、上传文件、缓存）不得入库。

## 3. 工作流（自主闭环）

Claude 独立完成全流程，无需派单或审批：

1. 明确需求 → 写 `docs/requirements/` 文档（含可量化验收标准）。
2. 设计 → 写 `docs/design/` 文档（关键取舍记 ADR）。
3. 实现 → 仅修改 `app/**` 与 `tests/**`。
4. 验证 → 运行测试与 lint，确保全绿。
5. 自检 → `git status` + `git diff` 复核改动范围。
6. 提交 → `git commit`，消息格式 `type(scope): 描述`。
7. 遇到不可逆操作（`git push` / 删除历史 / 强制重置）→ 停下来向用户确认，不自行执行。

## 4. 技术约定

- 技术栈：由设计阶段确定并写入 `docs/design/`，确定前不要假设。
- Python 解释器：使用仓库内 `.venv/bin/python`（创建后固定绝对路径），禁止系统 `python3`（缺依赖、版本不一致）。当前要求 Python 3.12+（见 `docs/design/00-tech-stack-adr.md`）。
- CI：`.github/workflows/ci.yml`（push / PR 触发，flake8 + pytest）。

## 5. 验收口径（每轮提交前自检）

- 测试全绿，无 skipped 遗漏、无失败。
- lint 无新增错误。
- 需求文档中的验收标准逐条可验证并有对应测试。
- 无临时文件误入提交（`.env`、`*.db`、`__pycache__/`、`uploads/` 等）。

## 6. 当前状态

- 定位：**单机原型 / 演示**。数据存储为 SQLite 单进程（`python app.py`），不面向多实例部署。
- 冻结方向：PostgreSQL、gunicorn、多实例部署、SQLite → PostgreSQL 数据搬家。现有相关代码、脚本、测试与 CI job 保留但只做维持，不再投入；双后端兼容层停止演进。
- 阶段：需求与设计已落盘（docs/requirements、docs/design）。已实现：物品发布/浏览/管理（含图片上传）、交换（以物易物）与成交（直接申领）请求、交易状态流转、站内通知与请求级协商对话、个人中心、评价与信任。页面写操作与个人页面要求登录，没有 guest 账号；交易完成由任一参与方确认。
- 下一步：按单机演示需要继续打磨体验；不做多实例与 PostgreSQL 演进。
