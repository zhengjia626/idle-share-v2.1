# 26-messages-branch-coverage-audit — 协商线分支级覆盖补强

> 关联规范：`CONTRIBUTING.md` §2（文档先行）、§4（协商线文件所有权）；
> 关联文档：`docs/design/21-negotiation-ac-coverage-audit.md`（验收语义审计）；
> 关联需求：`docs/requirements/02-exchange-request.md`、`docs/requirements/04-notifications.md`。

## 1. 与 21 号文档的分工

`21-negotiation-ac-coverage-audit.md` 做的是**验收语义**审计：把 21 条 AC 逐条对到用例断言。
本文件做的是**代码分支**审计：找出 `app/messages.py`、`app/notifications.py` 中从未被任何用例执行的行，
判断它们是否属于可经公开 API 触达的真实路径，只补可达分支。两者互补，不重复。

## 2. 审计结果

补强前：`app/messages.py` 92%（10 行未覆盖）、`app/notifications.py` 94%（4 行未覆盖）。

| 位置 | 分支含义 | 可达性 | 处理 |
|---|---|---|---|
| `messages.py` 152 | 回复链父通知已不存在 → 返回 `None` | 可达：`related_type=notification` 但父 ID 悬空 | 新增用例覆盖 |
| `messages.py` 192-197 | 通知列表批量解析 `related_type=trade` 的请求号 | 可达：交易类通知 | 新增用例覆盖 |
| `messages.py` 201-207 | 批量解析历史 `related_type=item` 通知 | 可达：存量数据兼容路径 | 新增用例覆盖 |
| `messages.py` 219 | 交易类通知取批量映射 | 可达 | 新增用例覆盖 |
| `messages.py` 221 | 物品类通知取历史映射 | 可达 | 新增用例覆盖 |
| `messages.py` 223 | 回复链通知回落逐条解析 | 可达 | 新增用例覆盖 |
| `notifications.py` 77 | 回复不存在的通知 → 404 | 可达：`POST /api/notifications/<id>/reply` | 新增用例覆盖 |
| `notifications.py` 120 | 标记不存在的通知已读 → 404 | 可达：`PATCH /api/notifications/<id>/read` | 新增用例覆盖 |
| `notifications.py` 63 | `mark_notification_read` 内部的 404 | **不可达**：`mark_read` 路由先做同一校验，内部兜底永不触发 | 不覆盖 |
| `notifications.py` 103 | `notify` 写入失败后回滚 | **不可达**：需注入数据库故障 | 不覆盖 |

## 3. 风险发现：同一解析逻辑存在两份实现

`messages.py` 里有两个「通知 → 请求线程」解析器：

- `request_id_for_notification`（单条，供 `reply_to_notification` 使用）；
- `request_ids_for_notifications`（批量，供 `/notifications` 页面使用，`app/web.py` 调用）。

批量版对 `trade` / `item` 各自写了一套 SQL，没有复用单条版。两份实现若漂移，
会出现「API 回复进对线程、页面链接指向空」或反之的静默不一致。
本 PR 新增的用例用**同一份数据同时校验四类上下文**（request / trade / item / 回复链）在页面上的解析结果，
并以「悬空父通知与未知类型不产生链接」锁定负向行为，作为后续重构时的回归网。

## 4. 新增用例

| 用例 | 覆盖 |
|---|---|
| `tests/test_negotiation.py::test_notifications_page_resolves_all_context_types` | 四类可解析上下文均指向同一线程；悬空父通知与未知 `related_type` 不渲染「查看协商」 |
| `tests/test_negotiation.py::test_mark_read_missing_notification_returns_404` | `PATCH /api/notifications/999999/read` → 404 |
| `tests/test_negotiation.py::test_reply_missing_notification_returns_404` | `POST /api/notifications/999999/reply` → 404 |

覆盖变化：`app/messages.py` 92% → **100%**；`app/notifications.py` 94% → **97%**（余 2 行为 §2 说明的不可达兜底）。

## 5. 边界

- 仅新增测试与本文档，不改动 `app/`、`templates/`、schema 与页面路由，无合并顺序依赖。
- 页面链接断言基于 `templates/notifications.html` 现有的「查看协商」文案与 `href="/requests/<id>/messages"` 结构；
  若后续改动该模板文案，需同步本用例（属页面线变更，应在 PR 中互相知会）。

## 6. 验证方式

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m flake8 app tests scripts
.venv/bin/python scripts/smoke_e2e.py
```
