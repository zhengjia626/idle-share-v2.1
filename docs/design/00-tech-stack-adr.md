# ADR: 技术栈选型

## 背景

本项目（闲置物品分享平台）需要 Web 应用承载前后端交互、持久化数据存储、统一的 HTTP 接口契约，以及可重复的自动化测试。选型需基于当前项目规模（标准单应用仓库，需求与设计尚未定案）做出保守、可维护的组合，并在存在多个合理方案时明确取舍理由。

## 决策

- **D1：Web 框架 = Python + Flask**
- **D2：数据存储 = SQLite**
- **D3：接口风格 = REST + JSON（API 优先），同时提供 Flask + Jinja2 服务端渲染页面（页面为辅，两者共存）**
- **D4：测试工具 = pytest + pytest-cov**
- **D5：Python 版本 = 3.12+**（3.9 已 EOL；CI 与本地 `.venv` 统一 3.12）
- **D6：依赖锁定 = `requirements.txt` 全量 `==` 锁定**（直接依赖 + 传递依赖）

## 备选方案

| 选型 | 备选方案 A | 备选方案 B | 决策与理由 |
| --- | --- | --- | --- |
| Web 框架 | FastAPI | Flask | 选 Flask。项目为标准单应用、MVP 阶段接口数量有限；Flask 轻量、路由简单、与 JSON 接口风格匹配，降低框架学习成本。FastAPI 功能更强但依赖较多，超出 MVP 需求。 |
| 数据存储 | PostgreSQL | SQLite | 选 SQLite。MVP 数据量小、部署简单；SQLite 以文件形式存储，无需单独数据库服务。PostgreSQL 方向现已冻结（见 CLAUDE.md「当前状态」）。 |
| 接口风格 | GraphQL | REST + JSON + Jinja2 页面 | 选 REST + JSON + Jinja2 页面。既有 REST/JSON 端点保持不变（向后兼容）；新增 Flask + Jinja2 服务端渲染页面（见 `02-api-contract.md` 的「页面路由」一节），页面为辅、API 优先。GraphQL 适合查询灵活，但对 MVP 过度设计。 |
| 测试工具 | unittest | pytest | 选 pytest + pytest-cov。pytest 简洁、支持参数化与 fixture，与验收标准（可量化）直接对应；unittest 功能更基础。 |

## 后果

- Flask 生态成熟，模板与静态资源处理便捷；若后续需要复杂后台管理界面，可拆为独立模块。
- SQLite 强一致性由事务保证，适合当前规模；项目定位为单机原型 / 演示，多实例部署与 PostgreSQL 迁移方向已冻结。
- Python 3.12+ 与全量依赖锁定：本地与 CI 解析一致；升级依赖需同步更新 `requirements.txt`。
- REST + JSON 契约可测试、可缓存；GraphQL 放弃，接口数量固定。
- 新增 Flask + Jinja2 服务端渲染页面，复用同一套数据访问与业务逻辑，页面路由返回 HTML，不改变既有 API 端点契约。
- pytest 与 pytest-cov 需在 `.venv` 内安装固定版本；CI 可直接运行。

## 决策摘要

| 决策项 | 决策值 | 备选方案 | 取舍结论 |
| --- | --- | --- | --- |
| Web 框架 | Flask | FastAPI | Flask 轻量，MVP 接口数量少。 |
| 数据存储 | SQLite | PostgreSQL | SQLite 部署简单，MVP 数据量小。 |
| 接口风格 | REST + JSON + Jinja2 页面 | GraphQL | 契约清晰，分页统一；页面为辅。 |
| 测试工具 | pytest | unittest | pytest 支持参数化与 fixture。 |
| Python 版本 | 3.12+ | 3.9 | 3.9 已 EOL，3.12 为当前 LTS。 |
| 依赖锁定 | 全量 `==` | 仅锁直接依赖 | 本地与 CI 解析一致，无漂移。 |
