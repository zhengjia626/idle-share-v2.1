# 12-region-division-filter — 标准行政区划地区筛选（Issue #30）

> 来源：GitHub issue #30（功能需求）。
> 关联需求：`docs/requirements/01-publish-browse.md` FR-02（列表浏览 / 筛选）。
> 关联设计：`docs/adr/30-region-division-filter.md`、`docs/specs/01-data-model.md`、
> `docs/specs/02-api-contract.md`。
> 状态：**已实现**（分支 `feature/issue30-region-division`）。

## 1. 需求

1. 首页按标准行政区划逐级筛选物品：省 → 市 → 区县 → 街道（乡镇），四级均可空（不选即不限）。
2. 发布 / 编辑物品页的地区四级下拉联动；**四级均可留空表示「不限」**，选了上级才能选下级。
3. 层级必须真实匹配：市必须属于所选省、区县必须属于所选市、街道必须属于所选区县；
   错配或「填了下级却没填上级」一律拒绝。
4. 存量 `region` 字段（自由文本）保留不动，仅用于详情页回显；**不再写入、不再参与筛选**。

## 2. 原型

- `docs/prototypes/04-region-filter.html`
  - 画面 ①：首页地区筛选（四级联动，逐级可空）
  - 画面 ②：发布物品 · 地区选择（含「不限」兜底）
  - 画面 ③：实现说明与已确认决策

> 原型中「省市区县必填」的口径已被 Q4 决策 B 覆盖（每级都提供「不限」），
> 以本文档 §3 为准。

## 3. 已确认决策

| # | 决策 | 选项 | 落地方式 |
|---|---|---|---|
| Q1 | 行政区划数据范围 | **B** 全量含街道（约 4 万条） | 采用 modood/Administrative-divisions-of-China 的 `dist/pcas-code.json`（WTFPL），经 `scripts/generate_admin_divisions.py` 拆分为 `static/admin-divisions/index.json` + 每省一个 `<code>.json`；实际 31 省 / 342 市 / 2978 区县 / **41352 街道** |
| Q2 | 首页筛选深度 | **B** 支持到街道级 | 首页四级下拉全开放；API 参数 `province`/`city`/`district`/`street` 逐级 AND 过滤 |
| Q3 | 存量 `region` 兼容 | **C** 仅保新结构，旧值降级展示 | `Item.region` 列保留；新物品不再写入；`query_items` 不再按 `region` 过滤；详情页无结构化字段时回显旧文本 |
| Q4 | 是否允许「其他/不确定」 | **B** 允许「不限/不确定」兜底 | 发布 / 编辑页每级首项为「不限」（value 空串）；服务端把空串归一为 NULL，**不强制必填**；数据库四列均可空 |

## 4. 验收标准（定稿）

| ID | 标准 | 验证 |
|---|---|---|
| R3-AC-1 | 首页可逐级选择省→市→区县→街道，结果只返回匹配地区的物品 | `tests/test_home_search.py::test_admin_division_filter` |
| R3-AC-2 | 四级全部留空可正常发布 / 编辑，四列存为 NULL | `tests/test_regions.py::test_all_levels_blank_means_unspecified`、`test_edit_can_clear_region` |
| R3-AC-3 | 只填上级（如省 + 市）可发布；选填的街道正确保存并在详情展示 | `tests/test_regions.py::test_partial_levels_are_accepted`、`test_edit_partial_update_keeps_other_levels` |
| R3-AC-4 | 层级错配、未知地区、填下级缺上级一律 400 并给出原因 | `tests/test_regions.py::test_mismatched_hierarchy_is_rejected`、`test_child_without_parent_is_rejected`、`test_unknown_levels_are_rejected` |
| R3-AC-5 | 编辑的部分更新不会留下错配层级 | `tests/test_regions.py::test_edit_rejects_inconsistent_partial_update`、`test_edit_clearing_parent_clears_children` |
| R3-AC-6 | 旧数据（只有自由文本 `region`）仍可浏览，详情页回显文本，但不参与筛选 | `tests/test_home_search.py::test_legacy_region_no_longer_filters`、`tests/test_regions.py::test_legacy_region_is_not_written` |
| R3-AC-7 | 行政区划静态数据可加载：31 省、每省文件四级结构完整、街道总量 > 4 万 | `tests/test_regions.py::test_static_division_data_is_loadable`、`test_every_province_file_has_four_levels`、`test_street_count_matches_documented_scope` |

## 5. 非范围

- 不做行政区域数据的管理后台；
- 不改请求 / 交易等其它业务逻辑；
- 街道级筛选依赖前端 JS 加载静态数据，无 JS 时地区下拉为空（仍可提交，表示不限）。

## 6. 实现落点

- 数据模型：`Item` 增加 `province` / `city` / `district` / `street`（均可空）+ 四个索引，
  见 `app/db.py` 的 `_ensure_item_admin_division_columns` / `_ensure_item_admin_division_indexes`；
- 校验与数据加载：`app/regions.py`（`validate_region`、`region_fields_from`、按省懒加载 + 缓存）；
- 接口：`app/items.py` 的 `insert_new_item` / `update_item_fields` / `query_items` / `list_items`；
- 页面：`app/web.py` + `templates/index.html`、`item_new.html`、`item_edit.html`、
  `item_detail.html`；前端联动脚本 `static/admin-divisions.js`（按需 fetch，不内联全量数据）；
- 静态数据：`static/admin-divisions/`（`index.json` + 31 个省文件 + `SOURCE.md`）。
