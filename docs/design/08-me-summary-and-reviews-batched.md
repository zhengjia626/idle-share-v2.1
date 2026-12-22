# 个人中心汇总与评价列表批量查询设计

## 背景

- `get_me_summary`（`GET /api/me/summary`）此前对用户发布的物品逐行调用
  `serialize_item`，产生 N+1 查询。
- `list_user_reviews`（`GET /api/users/{id}/reviews`）此前对每条评价查询
  reviewer 的显示名，产生 N+1 查询。

## 决策

- `get_me_summary` 改用批量序列化 `serialize_items`，items 部分不再逐行查询。
- `list_user_reviews` 将 reviewer ID 去重后一次性用 `IN (...)` 查询显示名
  （优先 display_name，否则 username，与 `user_display_name` 规则一致）。

## 影响

- `app/me.py` 导入 `serialize_items` 替代逐行 `serialize_item`。
- `app/reviews.py` `list_user_reviews` 批量加载 reviewer 显示名。
- 回归测试：`tests/test_batched_serializers.py`（me summary 与用户评价列表均无逐行查询）。
