# 12-region-division-filter — 标准行政区划地区筛选（Issue #30）

> 来源：GitHub issue #30（功能需求）。
> 关联需求：`docs/requirements/01-publish-browse.md` FR-02（列表浏览 / 筛选）。
> 状态：**原型待确认**（评审通过后再进入实现）。

## 1. 需求

1. 首页按标准行政区划逐级筛选物品：省 → 市 → 区县 → 街道（乡镇），四级均可空（不选即不限）。
2. 发布物品页的地区改为必选：省、市、区县必选，街道可选；允许选择「不限/不确定」作为兜底。
3. 存量 `region` 字段（自由文本）保留不动，新增结构化行政区划字段；旧数据在详情页降级展示为文本，不再参与筛选。
4. 先提供静态原型页面，确认交互与信息结构后再进入开发。

## 2. 原型

- `docs/prototypes/04-region-filter.html`
  - 画面 ①：首页地区筛选（四级联动，逐级可空）
  - 画面 ②：发布物品 · 地区必选（省市区县必填、街道可选，含「不限/不确定」兜底，未选齐时提交被拦截）
  - 画面 ③：实现说明与已确认决策

## 3. 已确认决策

| # | 决策 | 选项 | 说明 |
|---|---|---|---|
| Q1 | 行政区划数据范围 | **B** 全量含街道（约 4 万条） | 采用标准行政区划 JSON（省/市/区县/街道四级），放置 `static/admin-divisions.json` |
| Q2 | 首页筛选深度 | **B** 支持到街道级 | 首页四级下拉全开放，API 参数 `province`/`city`/`district`/`street` 并存 |
| Q3 | 存量 `region` 兼容 | **C** 仅保新结构，旧值降级展示 | `Item.region` 字段保留但不再写入；详情页若无结构化字段则回显旧文本；筛选仅走新字段 |
| Q4 | 是否允许「其他/不确定」 | **B** 允许「不限/不确定」兜底 | 发布页省/市/区县必选，但每级提供「不限/不确定」选项；数据库层面允许 NULL |

## 4. 验收标准（定稿）

| ID | 标准 | 验证 |
|---|---|---|
| R3-AC-1 | 首页可逐级选择省→市→区县→街道，结果只返回匹配地区的物品 | `tests/test_home_search.py::test_admin_division_filter` |
| R3-AC-2 | 发布物品页未选省/市/区县时无法提交，并给出明确提示 | `tests/test_item_new_edit.py::test_publish_requires_province_city_district` |
| R3-AC-3 | 街道可不选；选填时正确保存并在物品详情展示 | 同上 + `test_item_detail_shows_admin_division` |
| R3-AC-4 | 旧数据（只有自由文本 `region`）仍可浏览与展示，详情页回显文本 | `test_legacy_region_display` |
| R3-AC-5 | 行政区划 JSON 完整加载，四级联动无报错 | `test_admin_divisions_json_loads` |

## 5. 非范围

- 不做行政区域数据的管理后台；
- 不改请求 / 交易等其它业务逻辑。

## 6. 实现落点（初步）

- 数据模型：`Item` 增加省 / 市 / 区县 / 街道（或结构化 JSON 字段），同步更新 `docs/specs/01-data-model.md`，`app/db.py` 串行改表；
- 接口：`GET /api/items` 与首页 `/` 增加行政区划筛选参数；发布 / 编辑做三级必填校验；
- 页面：`templates/index.html`、`item_new.html`、`item_edit.html` 增加联动下拉；`static/` 放行政区划 JSON。
