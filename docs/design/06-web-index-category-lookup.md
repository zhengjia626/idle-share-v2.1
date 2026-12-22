# 列表序列化批量查询设计

## 背景

- Web 首页（`GET /`）此前对每个返回的物品执行
  `SELECT name FROM Category WHERE id = ?`（index 的循环 + `serialize_item` 的逐行查询）。
- API 列表端点（`GET /api/items` 等）同样通过 `query_items` 逐行调用
  `serialize_item`，列表页存在 N+1 查询。

## 决策

- 新增 `serialize_items(conn, rows)`：对一批 item 行做批量序列化，
  一次查询加载全部 Category 映射，一次查询批量加载该批次的 ItemImage URL，
  不再为每行发起查询。
- `query_items` 的列表结果改用 `serialize_items`（批量），单行接口
  （创建/详情等）继续使用 `serialize_item`（单行，N=1 无差异）。
- Web 首页 index() 的逐项 category 查询同样消除（列表序列化结果已含 category 名称）。

## 影响

- `app/items.py` 新增 `serialize_items`，`query_items` 使用它。
- `app/web.py` index() 复用列表序列化结果中的 `category` 字段，仅为下拉选项查询一次分类。
- 回归测试：首页/API 列表不再出现 `WHERE id = ?` 的逐行 category 查询
  （见 `tests/test_home_search.py::test_home_has_no_per_item_category_queries`）。

## 关联

- `docs/design/05-web-list-pagination.md`
