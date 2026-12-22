# 网页首页列表分页设计

## 背景

需求文档 `docs/requirements/01-publish-browse.md` FR-02 明确“列表分页每页 20 条”，
API 端点（`GET /api/items`）已支持 `page` / `per_page`（默认 20，最大 100）。
但 Web 首页（`GET /`）此前调用 `query_items(..., per_page=None)`，
把全部物品一次性渲染，未分页。

## 决策

- 网页首页列表改为与 API 一致的分页查询：
  - `page`：默认 1，最小 1，非法（非整数 / <1）→ 400。
  - `per_page`：默认 20，最大 100，非法 → 400。
  - 过滤参数 `q`、`category` 与分页参数共同作用；分页链接保留过滤条件。
- 首页渲染分页控件（上一页 / 下一页 / 第 x / y 页），仅在总条数超过单页时显示。
- 排序规则沿用 `created_at DESC, id DESC`。

## 影响

- `app/web.py` 的 `index()` 解析 `page`/`per_page` 并传入 `query_items`。
- `templates/index.html` 增加分页链接。
- 验收：默认每页 20 条；`?page=2` 返回第 2 页；`?per_page=5` 返回每页 5 条；
  非法 `page`/`per_page` 返回 400。

## 关联

- `docs/design/02-api-contract.md` 第 6 节（页面路由）的 `/` 行补充分页说明。
