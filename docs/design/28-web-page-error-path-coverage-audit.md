# 28-web-page-error-path-coverage-audit — 页面线错误路径覆盖补强

> 关联规范：`CONTRIBUTING.md` §2（文档先行）、§4（页面线文件所有权与 `web.py` 热点约束）；
> 关联文档：`docs/design/23-page-auth-ac-coverage-audit.md`（页面鉴权审计）；
> 关联需求：`docs/requirements/01-publish-browse.md`、`03-transaction-order.md`、`06-reviews.md`、`07-auth-session.md`。

## 1. 定位

`23-page-auth-ac-coverage-audit.md` 管的是**页面鉴权**（白名单、未登录跳转）。
本文件管**页面表单的错误路径**：页面 POST 动作在参数非法、对象状态不符、越权时的呈现行为。
不涉及鉴权规则，也不新增页面。

## 2. 约束遵守

`app/web.py` 是热点文件，**本 PR 一行都没改**：只新增 `tests/test_web_action_errors.py`、
`tests/test_trade_detail.py` 中的用例。新增页面逻辑一律不动，避免与后续页面线改动争抢同一文件。

## 3. 补强的错误路径

| 页面动作 | 触发条件 | 期望呈现 | 覆盖前 |
|---|---|---|---|
| `POST /items/new` | 带 `description` 的正常提交 | 302 跳详情，描述可见 | 未覆盖（正向分支也缺） |
| `POST /items/new` | `trade_method` 非法 | 400 | 未覆盖 |
| `POST /items/<id>/edit` | 名称为空 | 200 + 错误提示 | 未覆盖 |
| `POST /items/<id>/edit` | `trade_method` 非法 | 200 + 错误提示 | 未覆盖 |
| `POST /items/<id>/edit` | 物品已下架 | 200 + 「Only active items can be edited」 | 未覆盖 |
| `POST /items/<id>/delete` | 非本人操作 | 200 + 「Not the item owner」 | 未覆盖 |
| `POST /login` | 缺密码 | 400 | 未覆盖 |
| `POST /register` | 缺字段 | 400 | 未覆盖 |
| `POST /items/<id>/request` | `trade_method` 非法 | 400 | 未覆盖 |
| `POST /items/<id>/request` | `offered_item_id` 非数字 | 400 | 未覆盖 |
| `GET /requests?status=` / `GET /trades?status=` | 非法状态值 | 200（忽略筛选） | 未覆盖 |
| `GET /requests/<id>/messages` | 交换请求（含交换物） | 200，正确渲染 | 未覆盖 |
| `POST /me` | 正常提交资料 | 302，资料可见 | 未覆盖 |
| `POST /notifications/<id>/read` | 通知不存在 | 200 + 「Notification not found」 | 未覆盖 |
| `POST /notifications/<id>/reply` | 通知不存在 | 200 + 「Notification not found」 | 未覆盖 |
| `GET /?page=abc` | 分页参数非法 | 400 | 未覆盖 |
| `GET /?q=%20&category=%20` | 空白筛选值 | 200（归一化为无筛选） | 未覆盖 |
| `GET /trades/<id>` | 非参与方 | 403 | 未覆盖 |
| `POST /trades/<id>/complete` | 非参与方 | 200 + 「Not a participant of this trade」 | 未覆盖 |
| `POST /trades/<id>/review` | 交易未完成 | 200 + 「Trade must be completed before review」 | 未覆盖 |
| `POST /trades/<id>/review` | 评分非法 | 200 + 「Invalid rating」 | 未覆盖 |
| `POST /trades/<id>/review` | 卖家评买家（其余分支） | 302，评价记在被评价人名下 | 未覆盖 |

`app/web.py` 覆盖率：93% → **99%**（513 条语句中仅剩 5 行未执行）。

## 4. 残留的 5 行与理由

| 位置 | 含义 | 为什么不覆盖 |
|---|---|---|
| `web.py` 114 | `current_user_id()` 的 401 兜底 | 所有页面入口都先经 `require_login_for_pages` 重定向，未登录请求到不了这里 |
| `web.py` 168 | `trade_participants` 中 Trade 指向的请求缺失 | `Trade.request_id` 有外键约束，正常路径不悬空 |
| `web.py` 814 / 821 / 826 | `_trade_detail_data` 的 `abort(404)` 三处 | 分别对应「交易/请求/物品行缺失」，同样受外键保护 |

这 5 行属于**数据完整性兜底**，要覆盖必须直接篡改库表破坏约束，收益低于对测试套件的污染成本。

## 5. 新增用例

全部集中在两个既有文件，未新建测试文件：

- `tests/test_web_action_errors.py`：19 条（页面表单错误 + 两个筛选用例 + 交换线程渲染 + 越权详情/确认成交）；
- `tests/test_trade_detail.py`：3 条（未完成交易评价、非法评分、卖家评买家）。

## 6. 验证方式

```bash
.venv/bin/python -m pytest -q          # 415 passed
.venv/bin/python -m flake8 app tests scripts
.venv/bin/python scripts/smoke_e2e.py
```
