# Web 请求列表批量查询设计

## 背景

`app/web.py` 的 `_request_entries`（Web `/requests` 列表）此前对每条请求
执行 `SELECT name FROM Item WHERE id = ?`，列表 N 条请求时产生 N 次查询。

## 决策

- 将目标 item ID 去重后一次性用 `IN (...)` 批量查询名称。
- 仍查不到（item 已删除等）的条目 `target_item_name` 为空字符串，与原行为一致。

## 影响

- 回归测试：`tests/test_web_request_entries.py::test_request_entries_batched_item_lookup`。

## 回归测试

`tests/test_web_request_entries.py::test_request_entries_batched_item_lookup` 断言 `/requests` 页面不再出现 `WHERE id = ?` 逐行查询。
