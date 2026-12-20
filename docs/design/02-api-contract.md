# API 契约

本文档为 3 份 P0 SRS 的全部功能需求（共 15 条 FR）对应的 HTTP API 契约。所有接口返回 JSON；分页统一使用 query 参数 `page`（默认 1）与 `per_page`（默认 20，最大 100）。

基础路径：`/api`。错误响应统一为 `{ "error": { "code": "...", "message": "..." } }`。

## 1. 物品模块端点

### E1: POST /api/items（FR-01 物品发布）

- **方法**：POST
- **路径**：`/api/items`
- **请求参数/请求体**：JSON body，`name`（字符串，必填）、`category`（字符串，必填）、`description`（字符串，可选）、`trade_method`（字符串，必填，枚举：自提 / 邮寄 / 线下交换）、`images`（数组，可选，每项为 `{ "url": "string" }`，单张图片≤5MB，仅支持 jpg/png）。
- **成功响应**：`201 Created`，JSON：创建的物品对象 `{ "id": 1, "name": "...", "status": "正常" }`。
- **错误码**：400（参数无效）、401（未登录）、422（图片超过5MB或非 jpg/png）。

### E2: GET /api/items（FR-02 列表浏览、FR-05 关键词搜索）

- **方法**：GET
- **路径**：`/api/items`
- **请求参数**：查询参数 `page`（默认 1）、`per_page`（默认 20）、`category`（可选，筛选分类）、`q`（可选，关键词搜索，匹配名称或描述）。
- **成功响应**：`200 OK`，JSON：`{ "data": [物品对象], "page": 1, "per_page": 20, "total": 0 }`。
- **错误码**：400（无效分页参数）。

### E3: GET /api/items/{id}（FR-03 详情查看）

- **方法**：GET
- **路径**：`/api/items/{id}`
- **请求参数**：路径参数 `id`（整数）。
- **成功响应**：`200 OK`，JSON：物品详情对象（名称、分类名称、描述、期望成交方式、状态、发布时间、图片列表）。
- **错误码**：404（物品不存在或已删除）、400（id 非法）。

### E4: PATCH /api/items/{id}（FR-04 编辑）

- **方法**：PATCH
- **路径**：`/api/items/{id}`
- **请求参数/请求体**：JSON body，可更新 `name`、`category`、`description`、`trade_method`。
- **成功响应**：`200 OK`，JSON：更新后的物品对象。
- **错误码**：400（参数无效）、401（未登录）、404（物品不存在）。

### E5: POST /api/items/{id}/archive（FR-04 下架）

- **方法**：POST
- **路径**：`/api/items/{id}/archive`
- **请求参数**：路径参数 `id`（整数）。
- **成功响应**：`200 OK`，JSON：更新后的物品对象（`status: "已下架"`）。
- **错误码**：400（id 非法）、401（未登录）、404（物品不存在或已删除）。

### E6: DELETE /api/items/{id}（FR-04 删除）

- **方法**：DELETE
- **路径**：`/api/items/{id}`
- **请求参数**：路径参数 `id`（整数）。
- **成功响应**：`200 OK`，JSON：`"deleted": true`。
- **错误码**：400（id 非法）、401（未登录）、404（物品不存在或已删除）。

## 2. 交换与成交请求模块端点

### E7: POST /api/requests（FR-01 发起请求、FR-05 期望成交方式记录）

- **方法**：POST
- **路径**：`/api/requests`
- **请求参数/请求体**：JSON body，`target_item_id`（整数，必填）、`request_type`（字符串，必填，枚举：交换 / 成交）、`trade_method`（字符串，必填，枚举：自提 / 邮寄 / 线下交换）。
- **成功响应**：`201 Created`，JSON：创建的请求对象 `{ "id": 1, "status": "待处理" }`。
- **错误码**：400（参数无效）、401（未登录）、404（目标物品不存在或状态非正常）、409（同一物品已存在待处理请求）。

### E8: PATCH /api/requests/{id}（FR-05 期望成交方式记录）

- **方法**：PATCH
- **路径**：`/api/requests/{id}`
- **请求参数/请求体**：JSON body，`trade_method`（字符串，必填，枚举：自提 / 邮寄 / 线下交换）。
- **成功响应**：`200 OK`，JSON：更新后的请求对象。
- **错误码**：400（参数无效）、401（未登录）、404（请求不存在）、409（请求状态不是待处理）。

### E9: POST /api/requests/{id}/respond（FR-02 响应请求）

- **方法**：POST
- **路径**：`/api/requests/{id}/respond`
- **请求参数/请求体**：JSON body，`respond`（字符串，必填，枚举：accept / reject）。
- **成功响应**：`200 OK`，JSON：更新后的请求对象（`status: "已接受"` 或 `"已拒绝"`）。
- **错误码**：400（respond 非法）、401（未登录）、404（请求不存在）、409（请求状态不是待处理）。

### E10: POST /api/requests/{id}/cancel（FR-03 取消请求）

- **方法**：POST
- **路径**：`/api/requests/{id}/cancel`
- **请求参数**：路径参数 `id`（整数）。
- **成功响应**：`200 OK`，JSON：更新后的请求对象（`status: "已取消"`）。
- **错误码**：400（id 非法）、401（未登录）、404（请求不存在）、409（请求状态不是待处理）。

### E11: GET /api/requests（FR-04 请求状态查询）

- **方法**：GET
- **路径**：`/api/requests`
- **请求参数**：查询参数 `page`（默认 1）、`per_page`（默认 20）、`status`（可选，过滤请求状态）。
- **成功响应**：`200 OK`，JSON：`{ "data": [请求对象], "page": 1, "per_page": 20, "total": 0 }`。
- **错误码**：400（无效分页参数）。

## 3. 交易状态与订单模块端点

### E12: PATCH /api/trades/{id}（FR-01 状态流转）

- **方法**：PATCH
- **路径**：`/api/trades/{id}`
- **请求参数/请求体**：JSON body，`action`（字符串，必填，枚举：accept / cancel）。
- **成功响应**：`200 OK`，JSON：更新后的交易对象。
- **错误码**：400（action 非法）、401（未登录）、404（交易不存在）、409（非法状态迁移）。

### E13: POST /api/trades/{id}/complete（FR-02 交易完成）

- **方法**：POST
- **路径**：`/api/trades/{id}/complete`
- **请求参数**：路径参数 `id`（整数）。
- **成功响应**：`200 OK`，JSON：更新后的交易对象（`status: "已完成"`）。
- **错误码**：400（id 非法）、401（未登录）、404（交易不存在）、409（交易未满足完成条件）。

### E14: POST /api/trades/{id}/cancel（FR-03 交易取消）

- **方法**：POST
- **路径**：`/api/trades/{id}/cancel`
- **请求参数**：路径参数 `id`（整数）。
- **成功响应**：`200 OK`，JSON：更新后的交易对象（`status: "已取消"`）。
- **错误码**：400（id 非法）、401（未登录）、404（交易不存在）、409（交易状态不允许取消）。

### E15: GET /api/trades（FR-04 交易记录查询）

- **方法**：GET
- **路径**：`/api/trades`
- **请求参数**：查询参数 `page`（默认 1）、`per_page`（默认 20）、`status`（可选，过滤交易状态）。
- **成功响应**：`200 OK`，JSON：`{ "data": [交易对象], "page": 1, "per_page": 20, "total": 0 }`。
- **错误码**：400（无效分页参数）。

### E16: GET /api/trades/{id}/transitions（FR-05 状态迁移合法性校验）

- **方法**：GET
- **路径**：`/api/trades/{id}/transitions`
- **请求参数**：路径参数 `id`（整数）。
- **成功响应**：`200 OK`，JSON：`{ "transitions": ["accept", "cancel"] }`（列出该交易状态允许的动作）。
- **错误码**：400（id 非法）、401（未登录）、404（交易不存在）。

## 4. 错误码汇总

- `400` 参数无效（缺失必填字段、类型错误、分页参数非法）。
- `401` 未登录或未授权。
- `404` 资源不存在或已删除。
- `409` 状态冲突（非法状态迁移、重复待处理请求）。

## 5. 页面路由

本节定义 Web 应用（Flask + Jinja2 服务端渲染）的页面路由。页面路由返回 HTML，不属于 JSON API，不改变既有端点契约。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/` | 首页物品列表（名称/分类/发布时间，链接详情） |
| GET | `/items/<int:item_id>` | 物品详情（名称/描述/分类/图片/期望成交方式/发布时间） |
| GET | `/items/new` | 发布表单页 |
| POST | `/items/new` | 复用物品创建逻辑，成功重定向到 `/items/<id>` |
| GET | `/login` | 登录表单页 |
| GET | `/register` | 注册表单页 |
| GET | `/requests` | 请求列表（含状态） |
| GET | `/trades` | 交易/订单列表（含状态流转） |

页面对未登录用户开放；写操作本轮不强制鉴权拦截。
