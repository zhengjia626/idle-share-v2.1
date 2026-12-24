# 验收标准验证报告

本报告核对三个 SRS（物品发布与浏览 / 交换与成交请求 / 交易状态与订单）中的可量化验收标准，对照测试套件验证。

测试套件：`.venv/bin/python -m pytest -q` → 240 passed；`.venv/bin/python -m flake8 app tests scripts` → 无错误。

## 01 物品发布与浏览（docs/requirements/01-publish-browse.md）

| 验收标准 | 状态 | 证据 |
| --- | --- | --- |
| 提交合法物品后，该物品出现在列表第 1 页第 1 条 | ✅ | `test_new_item_first_in_list`（列表按创建时间降序，`created_at DESC, id DESC`） |
| 单张图片≤5MB，且仅支持 jpg/png | ✅ | URL 形式图片仅支持 jpg/png（`test_create_item_invalid_image`）；文件上传端点校验扩展名（`test_upload_item_image_invalid_ext`）与 5MB 上限（`test_upload_item_image_too_large`） |
| 列表分页每页 20 条 | ✅ | `test_list_items_default_per_page` 断言默认 `per_page=20`；`test_list_requests_invalid_pagination` 等覆盖分页参数校验 |
| 详情页显示名称、分类、描述、图片、期望成交方式、状态、发布时间 | ✅ | `test_get_item_returns_detail_fields` 断言 name/description/trade_method/status/created_at/images，`category` 为分类名称（books） |
| 下架后，该物品不再出现在列表 | ✅ | `test_archive_item`（列表 total 变为 0） |
| 删除后，该物品在列表中不再出现 | ✅ | `test_deleted_item_not_in_list` |

## 02 交换与成交请求（docs/requirements/02-exchange-request.md）

| 验收标准 | 状态 | 证据 |
| --- | --- | --- |
| 发起请求响应时间 P95≤2s | ✅ | `docs/design/04-load-test-report.md`（p95=7ms ≤ 2s） |
| 请求列表分页每页 20 条 | ✅ | `test_list_requests_structure`（`per_page == 20`） |
| 接受请求后，请求状态变为已接受 | ✅ | `test_respond_accept` |
| 取消请求后，请求状态变为已取消 | ✅ | `test_cancel_request_success` |
| 目标物品 ID 非法时，请求返回错误响应且不保存数据 | ✅ | `test_create_request_item_not_found`（404，无记录保存） |

## 03 交易状态与订单（docs/requirements/03-transaction-order.md）

| 验收标准 | 状态 | 证据 |
| --- | --- | --- |
| 合法状态迁移共 4 组（待处理→已接受、待处理→已取消、已接受→完成、已接受→取消） | ✅ | 待处理→已接受（`test_update_trade_success`）、待处理→已取消（`test_update_trade_cancel_from_pending`）、已接受→完成（`test_complete_success`）、已接受→取消（`test_cancel_trade_from_accepted`）；SRS（docs/requirements/03-transaction-order.md）与 data model 已统一为 4 组
| 交易完成响应时间 P95≤2s | ✅ | `docs/design/04-load-test-report.md`（p95=8ms ≤ 2s） |
| 取消后，交易状态为已取消 | ✅ | `test_update_trade_cancel_from_pending`、`test_cancel_trade_from_accepted` |
| 查询支持按状态筛选，列表分页每页 20 条 | ✅ | `test_list_trades_status_filter`（状态筛选 + 分页参数校验） |
| 非法状态迁移被拒绝，且交易数据保持不变 | ✅ | `test_update_trade_not_pending`、`test_complete_twice`、`test_cancel_trade_twice`（均 409） |

## 4-6 增量模块（消息通知 / 个人中心与评价）

模块 4（站内消息通知）、5（个人中心与账户）、6（评价与信任）的需求文档分别落在 `docs/requirements/04-notifications.md`、`05-me.md`、`06-reviews.md`，端点契约见 `docs/design/02-api-contract.md` 第 4 节（E17–E26）。测试覆盖：通知列表/已读/回复（`tests/test_notifications.py`）、个人资料更新与聚合视图（`tests/test_me.py`）、评价创建/列表/信任度（`tests/test_reviews.py`）、请求与交易页面状态筛选（`tests/test_list_page_access.py`）。

## 08 访问控制与图片上传（docs/requirements/08-access-control.md）

验收标准 1–14 由 `tests/test_access_control.py` 逐条覆盖：物品管理越权（403 且数据不变）、请求响应/取消/改成交方式越权（403 且请求不变、未创建交易）、资源不存在 404、权限先于状态校验、页面按钮按角色显示、页面「拒绝」、页面通知已读越权、上传图片可访问（`Content-Type` 与 `nosniff`）、大写扩展名、伪装扩展名、其它扩展名、路径穿越 404、存量 URL 规范化（重复启动幂等）。5MB 上限沿用 `tests/test_items.py::test_upload_item_image_too_large`。
