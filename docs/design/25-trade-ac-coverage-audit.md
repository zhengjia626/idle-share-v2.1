# 25-trade-ac-coverage-audit — 交易线验收覆盖审计

> 关联规范：`CONTRIBUTING.md` §2（文档先行）、§4（交易线文件所有权）；
> 关联需求：`docs/requirements/03-transaction-order.md`、`docs/requirements/06-reviews.md`；
> 参照做法：`docs/design/21-negotiation-ac-coverage-audit.md`（协商线同类审计）。

## 1. 目的

交易线（`app/trade.py`、`app/reviews.py`、`app/me.py`）在 345 个用例下覆盖率为
96% / 91% / 100%，其中 `app/reviews.py` 是五条业务线中最低的一支。本审计把两份
SRS 的可量化验收标准逐条对照到具体测试用例，标出**没有用例兜底的验收条款**与
**未被任何用例触达的分支**，只补缺口，不改动业务实现。

## 2. `03-transaction-order.md` 验收标准对照

| AC | 内容 | 现有覆盖用例 | 结论 |
|---|---|---|---|
| 1 | 合法状态迁移共 4 组 | `test_update_trade_success`、`test_update_trade_cancel_from_pending`、`test_complete_success`、`test_cancel_trade_from_accepted` | 已覆盖 |
| 2 | 取消后状态为已取消 | `test_update_trade_cancel_from_pending`、`test_cancel_trade_from_accepted` | 已覆盖 |
| 3 | 按状态筛选、分页每页 20 条 | `test_list_trades_status_filter`（筛选）、`test_list_trades_invalid_pagination`（非法参数） | **缺口**：无任何用例断言默认页大小为 20、也无跨页数据切分验证 |
| 4 | 非法迁移被拒绝且数据不变 | `test_update_trade_invalid_action`、`test_update_trade_not_pending`、`test_complete_not_accepted`、`test_complete_twice` | 已覆盖 |
| 5 | 完成后目标物品与交换物下架，不再出现在物品列表 | `test_completing_swap_archives_items_and_cancels_other_requests`、`test_completing_deal_archives_only_target_item`（仅断言物品状态） | **缺口**：无用例断言“已下架的物品从物品列表/详情中消失” |
| 6 | 完成后其余待处理请求取消且通知发起人 | `test_completing_swap_archives_items_and_cancels_other_requests`（请求状态）；通知仅 `trade_cancelled`（`test_update_trade_cancel_from_accepted_notifies_request_owner`） | **缺口**：`trade_completed` 通知无断言 |
| 7 | 交换物已非正常 → 409 且全部不变 | `test_completion_fails_when_offered_item_gone_and_changes_nothing` | 已覆盖 |

## 3. `06-reviews.md` 验收标准对照

| AC | 内容 | 现有覆盖用例 | 结论 |
|---|---|---|---|
| 1 | `rating` 非整数或越界 → 422 | `test_create_review_rating_not_integer`、`test_rating_out_of_range_rejected`、`test_create_review_bool_rating` | 已覆盖 |
| 2 | 交易未完成 → 409 且不保存 | `test_create_review_trade_not_completed`、`test_create_review_trade_not_completed_does_not_save` | 已覆盖 |
| 3 | 非交易参与者 → 403 | `test_create_review_non_participant` | 已覆盖 |
| 4 | 评价自己 → 400 | `test_create_review_self_rejected` | 已覆盖 |
| 5 | 同一交易重复评价 → 409 | `test_duplicate_review_rejected` | 已覆盖 |
| 6 | 信任度 = 平均分（1 位小数）与数量 | `test_user_reviews_and_trust`、`test_trust_average_with_multiple_reviews` | 已覆盖 |

FR-01 中未进入可量化 AC、但也属于契约的校验：

| 契约点 | 现状 | 结论 |
|---|---|---|
| 交易 ID 不存在 → 404 | 无用例 | **缺口** |
| `comment` 为字符串或 `null`，其它类型 → 422 | 无用例 | **缺口** |
| 被评价方显示名优先取 `display_name`，否则取 `username` | 仅覆盖 `username` 回退路径 | **缺口**：`display_name` 分支未被触达 |
| 反向评价（卖家评买家）的 `reviewee_id` 归属正确 | 所有用例均为“请求方评卖家” | **缺口**：`reviewee_id` 的 else 分支从未执行 |

## 4. 本次补齐的用例

| 新增用例 | 覆盖对象 | 对应 AC / 契约 |
|---|---|---|
| `test_list_trades_paginates_twenty_per_page` | `app/trade.py` `list_trades` 默认页大小与跨页切分 | 03-AC3 |
| `test_complete_archives_item_and_hides_it_from_listing` | 完成后物品下架、详情 404、列表不返回 | 03-AC5 |
| `test_complete_notifies_requester` | `trade_completed` 通知交易对方 | 03-AC6 |
| `test_complete_trade_not_found` / `test_cancel_trade_not_found` | 不存在交易 ID 的 404 | `app/trade.py` 404 分支 |
| `test_complete_rejects_request_not_accepted` | 交易已接受但请求状态不同步 → 409 | `app/trade.py` 请求状态守卫 |
| `test_create_review_trade_not_found` | 不存在交易 ID 的 404 | 06-FR-01 |
| `test_create_review_comment_must_be_string` | `comment` 非字符串 → 422，`null` 合法 | 06-FR-01 |
| `test_owner_reviews_requester_uses_display_name` | 反向评价归属 + `display_name` 优先 | 06-AC3/AC4 相邻路径、06-§6 |

## 5. 明确不覆盖的分支

以下分支属于数据完整性兜底，在正常 API 调用下不可达，不为它们构造畸形库：

- `app/reviews.py` `get_trade_participants` 的 `Request not found`（28 行）、`Item not found`（34 行）：`Trade.request_id` 与 `ExchangeRequest.target_item_id` 均为外键，正常路径不会悬空。
- `app/reviews.py` `user_display_name` 的 `return None`（44 行）：被评价方必然存在。
- `app/trade.py` 事务回滚分支（129-131 行）：仅数据库异常时触发，需注入故障才能覆盖，收益低于测试脆弱性成本。

## 6. 验证方式

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m flake8 app tests scripts
.venv/bin/python scripts/smoke_e2e.py
```

本 PR 只新增测试与本文档，不改动 `app/`、`templates/`、`app/db.py`，因此不涉及合并顺序中的上游依赖。
