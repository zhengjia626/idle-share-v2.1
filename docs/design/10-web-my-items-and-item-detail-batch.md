# Web「我的物品」与物品详情批量查询设计

## 背景

- `_my_items_for`（Web `/items/mine` 列表）此前逐行调用 `serialize_item`，
  每个物品各发 category/image 查询（N+1）。
- 物品详情页（`/items/<id>`）在 `serialize_item` 之后再次查询 category，
  属于重复查询。

## 决策

- 我的物品列表改用批量序列化 `serialize_items`。
- 详情页的 `category_name` 直接复用 `serialize_item` 已产出的 `category` 字段。

## 影响

- `app/web.py`：`_my_items_for` 使用 `serialize_items`；`item_detail`
  `category_name` 由 `data.get("category", "")` 提供。
- 回归：现有我的物品列表与详情页测试保持通过。
