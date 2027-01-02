# ADR: Issue #30 标准行政区划地区筛选决策记录

## 背景

Issue #30 要求引入标准行政区划（省 → 市 → 区县 → 街道）替代 R-002 的自由文本 `region` 字段，
实现首页四级联动筛选与发布 / 编辑页的地区选择。首轮实现后经实测评审，发现决策与实现存在偏差
（「不限」未落地、编辑可绕过校验、层级错配可入库、数据量不足、全量数据内联），本 ADR 记录最终取舍。

## 决策

| 决策项 | 决策值 | 备选方案 | 取舍理由 |
|--------|--------|----------|----------|
| **D1：行政区划数据范围与来源** | **全量含街道**；数据源采用 modood/Administrative-divisions-of-China 的 `dist/pcas-code.json`（WTFPL），31 省 / 342 市 / 2978 区县 / **41352 街道** | A. 仅省市区县（~3 千条）<br>B. 手工整理示例数据 | 街道级数据完整才能支撑「自提」场景的精准匹配；社区数据集已按区划代码整理且许可宽松（无署名要求），优于自行拼装。生成产物与来源、许可一并落盘（`static/admin-divisions/SOURCE.md`）。 |
| **D2：首页筛选深度** | **支持到街道级** | A. 仅到区县级 | 与 D1 一致：既有全量数据，前端四级下拉全开放，API 参数 `province`/`city`/`district`/`street` 逐级 AND 过滤，不额外增加后端复杂度。 |
| **D3：存量 `region` 兼容** | **仅保新结构，旧值降级展示**；新物品不再写入 `region`，`query_items` 不再按 `region` 过滤 | A. 并行保留双字段筛选<br>B. 一次性迁移映射 | 旧 `region` 为自由文本（如「北京」「杭州西湖」），规则映射不可靠；保留列零成本，详情页回显旧文本即可。**筛选只走结构化字段**，避免「隐藏下拉仍可提交」的半吊子状态。 |
| **D4：是否允许「不限/不确定」** | **允许，四级均可留空**；发布 / 编辑页每级首项为「不限」（空串），服务端归一为 NULL，不强制必填 | A. 不允许，强制选到区县 | 真实场景中用户可能不愿透露精确位置、或物品跨区流通。首轮实现误做成「省市区县必填」，与本决策冲突，评审后改为四级可空。 |
| **D5：层级一致性校验** | **服务端强校验**：下级必须属于上级（省 → 市 → 区县 → 街道逐级匹配）；填了下级却没填上级、层级错配、未知地区一律 400 | A. 仅前端级联限制<br>B. 不校验 | 前端级联可被绕过（直接调 API / 篡改表单）；错配数据入库后任何筛选都匹配不到，属静默脏数据。校验集中在 `app/regions.py`，API 与页面共用。 |
| **D6：静态数据加载方式** | **按省拆分 + 按需 fetch**：`index.json`（省级索引，~1.6 KB）+ 每省一个 `<code>.json`；前端 `static/admin-divisions.js` 懒加载并缓存 | A. 单个全量 JSON<br>B. 内联进模板 | 首轮把全量树内联进三个页面；按 D1 的 4 万条街道计算，单页体积将达 MB 级。拆分后首屏只取索引（~1.6 KB），选中某省再取该省文件（5–40 KB），服务端校验同样按省懒加载并缓存。 |

## 数据模型变更

`Item` 表新增四列（均可空，存量数据无需回填）：

```sql
ALTER TABLE Item ADD COLUMN province VARCHAR(64);
ALTER TABLE Item ADD COLUMN city VARCHAR(64);
ALTER TABLE Item ADD COLUMN district VARCHAR(64);
ALTER TABLE Item ADD COLUMN street VARCHAR(64);
```

- 索引：`idx_item_province` / `idx_item_city` / `idx_item_district` / `idx_item_street`。
- 旧 `region` 列**保留不变**，不再写入，仅用于旧数据回显。

## 接口契约变更

- `GET /api/items`、`GET /` 新增查询参数 `province`、`city`、`district`、`street`（均可空，逐级 AND 过滤）；
  旧 `region` 参数**废弃并忽略**。
- `POST /api/items`、`PATCH /api/items/{id}`、`POST /items/new`、`POST /items/{id}/edit`
  请求体新增四字段；四级均可空（表示「不限」），非空时按 D5 校验。
- 编辑为部分更新：未提供的层级沿用现有值，合并后整体校验，避免留下错配层级。

## 后果

- 存量物品在行政区划筛选中**不再出现**（无结构化字段），但可通过关键词 / 分类找到；详情页仍可见旧 `region` 文本。
- 新物品的地区可完全为空（「不限」），也可精确到街道；层级一致性由服务端保证，脏数据无法入库。
- 首页 / 发布 / 编辑页的地区下拉依赖前端 JS 按需加载静态数据；无 JS 时下拉为空，仍可提交（表示不限）。
- 静态数据约 700 KB（31 个省文件），随仓库提交；重新生成需重新下载数据源（命令见 `static/admin-divisions/SOURCE.md`）。

## 验收标准对应

见 `docs/requirements/12-region-division-filter.md` 表 4（R3-AC-1 至 R3-AC-7）。

## 关联文档

- `docs/requirements/12-region-division-filter.md`（需求与验收标准）
- `docs/specs/01-data-model.md`（数据模型）
- `docs/specs/02-api-contract.md`（API 契约）
- `docs/prototypes/04-region-filter.html`（静态原型）
