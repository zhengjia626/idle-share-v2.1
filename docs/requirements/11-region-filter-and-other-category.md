# 11-region-filter-and-other-category — 物品地区筛选与「其他」分类

> 来源：`docs/requirements/10-backlog.md` R-002。
> 关联需求：`docs/requirements/01-publish-browse.md` FR-02（列表浏览/筛选）、
> `docs/requirements/02-exchange-request.md`。

## 1. 范围

1. 物品新增可选「地区」字段；发布/编辑物品表单可填写地区，物品详情页展示地区。
2. 首页物品列表增加「地区」筛选下拉（全部地区 + 当前正常物品中出现过的地区）。
3. 请求列表/API 支持按 `region` 过滤。
4. 默认新增「其他」分类，供无法归入现有分类的物品使用；应用初始化时自动补齐。

## 2. 验收标准

| ID | 标准 | 验证 |
|---|---|---|
| R2-AC-1 | 通过 API 创建带 `region` 的物品后，`GET /?region=北京` 只返回该地区物品 | `tests/test_home_search.py::test_region_filter` |
| R2-AC-2 | `GET /api/items?region=<地区>` 支持地区筛选 | 同上（页面与 API 共用 `query_items`） |
| R2-AC-3 | 数据库初始化后 Category 中存在「其他」分类 | `tests/test_home_search.py::test_default_other_category_exists` |
| R2-AC-4 | 已有数据库启动时自动补 `Item.region` 列与「其他」分类（幂等） | `app/db.py::_ensure_item_region_column` / `_ensure_default_category` |

## 3. 非范围

- 不新增地区主数据表；地区为可选自由文本。
- 不改请求/交易其它业务逻辑。
