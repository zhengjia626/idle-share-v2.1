# ADR: Issue #30 标准行政区划地区筛选决策记录

## 背景

Issue #30 要求引入标准行政区划（省 → 市 → 区县 → 街道）替代 R-002 的自由文本 `region` 字段，实现首页四级联动筛选与发布页三级必填校验。决策前存在四个关键待确认问题（Q1–Q4），需明确取舍后再进入实现。

## 决策

| 决策项 | 决策值 | 备选方案 | 取舍理由 |
|--------|--------|----------|----------|
| **D1：行政区划数据范围** | **全量含街道（约 4 万条）** | A. 仅省市区县（~3 千条） | 街道级数据完整才能支撑「自提」场景的精准匹配；静态 JSON 体积 ~2 MB，gzip 后 <300 KB，首页异步加载可接受。 |
| **D2：首页筛选深度** | **支持到街道级** | A. 仅到区县级 | 与 D1 一致：既有全量数据，前端四级下拉全开放，API 参数 `province`/`city`/`district`/`street` 并存，不额外增加后端复杂度。 |
| **D3：存量 `region` 兼容** | **仅保新结构，旧值降级展示** | A. 并行保留双字段<br>B. 一次性迁移映射 | 旧 `region` 为自由文本（如「北京」「杭州西湖」），规则映射不可靠；保留字段零成本，详情页回显旧文本，筛选完全走新结构化字段，避免数据清洗风险。 |
| **D4：是否允许「不限/不确定」** | **允许，作为兜底选项** | A. 不允许，强制选到区县 | 真实场景中用户可能不愿透露精确街道、或物品跨区流通；「不限」选项对应数据库 NULL，前端校验只要求省/市/区县非空，街道可为空。 |

## 数据模型变更

`Item` 表新增四列（均可空，避免存量数据 NOT NULL 报错）：

```sql
ALTER TABLE Item ADD COLUMN province VARCHAR(64);
ALTER TABLE Item ADD COLUMN city VARCHAR(64);
ALTER TABLE Item ADD COLUMN district VARCHAR(64);
ALTER TABLE Item ADD COLUMN street VARCHAR(64);
```

- 索引：`CREATE INDEX idx_item_province ON Item(province);` 同理 city/district/street，供筛选加速。
- 旧 `region` 列**保留不变**，不再写入，仅用于旧数据回显。

## 接口契约变更

- `GET /api/items`、`GET /` 新增查询参数：`province`、`city`、`district`、`street`（均可空，逐级 AND 过滤）。
- `POST /items/new`（页面）、`POST /api/items`（API）请求体新增 `province`、`city`、`district`、`street`；校验前三者非空。
- 旧 `region` 参数废弃：API 仍接受但忽略，页面不再渲染。

## 静态资源

- `static/admin-divisions.json`：标准行政区划四级树结构，约 4 万条街道，生成脚本 `scripts/generate_admin_divisions.py`。
- 前端 `templates/index.html`、`item_new.html`、`item_edit.html` 引入联动下拉组件，按需加载 JSON（或内联省级、按需 fetch 子级）。

## 后果

- 存量物品在筛选中**不再出现**（因无结构化字段），但可通过关键词/分类找到；详情页仍可见旧 `region` 文本。
- 发布新物品必须选到区县级，数据质量显著提升，利于「同城自提」匹配。
- 静态 JSON 体积可控，首页加载策略：省级内联（~30 条），市/区/街按需异步 fetch，首屏无感知。

## 验收标准对应

见 `docs/requirements/12-region-division-filter.md` 表 4（R3-AC-1 至 R3-AC-5）。

## 关联文档

- `docs/requirements/12-region-division-filter.md`（需求与验收标准）
- `docs/specs/01-data-model.md`（数据模型）
- `docs/specs/02-api-contract.md`（API 契约）
- `docs/prototypes/04-region-filter.html`（静态原型）