# 验收标准验证报告

本报告核对三个 SRS（物品发布与浏览 / 交换与成交请求 / 交易状态与订单）中的可量化验收标准，对照测试套件验证。

测试套件：`.venv/bin/python -m pytest -q` → 66 passed；`.venv/bin/python -m flake8 app tests` → 无错误。

## 01 物品发布与浏览（docs/requirements/01-publish-browse.md）

| 验收标准 | 状态 | 证据 |
| --- | --- | --- |
| 提交合法物品后，该物品出现在列表第 1 页第 1 条 | ✅ | `test_new_item_first_in_list`（列表按创建时间降序，`created_at DESC, id DESC`） |
| 单张图片≤5MB，且仅支持 jpg/png | ⚠️ 部分 | 仅支持 jpg/png 已实现（`test_create_item_invalid_image` 拒绝 .gif）；≤5MB 无法验证——图片以 URL 存储（`images: [{url}]`），无文件上传端点，5MB 约束在 MVP 中不适用 |
| 列表分页每页 20 条 | ⚠️ 部分 | 实现默认 `per_page=20`、最大 100（`test_list_requests_invalid_pagination` 等覆盖分页参数校验）；items 模块未显式断言默认 20 |
| 详情页显示名称、分类、描述、图片、期望成交方式、发布时间 | ⚠️ 部分 | `test_get_item_returns_detail_fields` 断言 name/description/trade_method/status/created_at/images；"分类"目前返回 `category_id`，无分类名称（已知差距） |
| 下架后，该物品不再出现在列表 | ✅ | `test_archive_item`（列表 total 变为 0） |
| 删除后，该物品在列表中不再出现 | ✅ | `test_deleted_item_not_in_list` |

## 02 交换与成交请求（docs/requirements/02-exchange-request.md）

| 验收标准 | 状态 | 证据 |
| --- | --- | --- |
| 发起请求响应时间 P95≤2s | ⚠️ 性能指标，无法在单元测试中验证 | 需压测 |
| 请求列表分页每页 20 条 | ✅ | `test_list_requests_structure`（`per_page == 20`） |
| 接受请求后，请求状态变为已接受 | ✅ | `test_respond_accept` |
| 取消请求后，请求状态变为已取消 | ✅ | `test_cancel_request_success` |
| 目标物品 ID 非法时，请求返回错误响应且不保存数据 | ✅ | `test_create_request_item_not_found`（404，无记录保存） |

## 03 交易状态与订单（docs/requirements/03-transaction-order.md）

| 验收标准 | 状态 | 证据 |
| --- | --- | --- |
| 合法状态迁移共 3 组（待处理→已接受、已接受→完成、已接受→取消） | ⚠️ 实现支持 4 条迁移 | 待处理→已接受（`test_update_trade_success`）、待处理→已取消（`test_update_trade_cancel_from_pending`）、已接受→完成（`test_complete_success`）、已接受→取消（`test_cancel_trade_from_accepted`）。SRS 写"3组"与 E12 action 枚举（含 cancel）存在矛盾，以 data model 的"状态机为 待处理 → 已接受 → 已完成，或 已接受 → 已取消"为准，待统一 SRS |
| 交易完成响应时间 P95≤2s | ⚠️ 性能指标，无法在单元测试中验证 | 需压测 |
| 取消后，交易状态为已取消 | ✅ | `test_update_trade_cancel_from_pending`、`test_cancel_trade_from_accepted` |
| 查询支持按状态筛选，列表分页每页 20 条 | ✅ | `test_list_trades_status_filter`（状态筛选 + 分页参数校验） |
| 非法状态迁移被拒绝，且交易数据保持不变 | ✅ | `test_update_trade_not_pending`、`test_complete_twice`、`test_cancel_trade_twice`（均 409） |

## 已知差距与待定事项

1. **图片≤5MB**：MVP 图片为 URL，无上传端点，无法校验大小。
2. **物品详情缺分类名称**：`GET /api/items/<id>` 返回 `category_id`，无 `category` 名称字段。
3. **Trade 状态机迁移数**：见上表 ⚠️ 项。
4. **性能指标（P95≤2s）**：需压测环境验证，不属于单元测试范围。
