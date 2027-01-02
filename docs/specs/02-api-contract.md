# API 契约

本文档为 3 份 P0 SRS 的全部功能需求（共 15 条 FR）对应的 HTTP API 契约；另含已实现的账户认证接口（模块 5，`docs/requirements/05-me.md`）。所有接口返回 JSON；分页统一使用 query 参数 `page`（默认 1）与 `per_page`（默认 20，最大 100）。

基础路径：`/api`。错误响应统一为 `{ "error": { "code": "...", "message": "..." } }`。

## 0. 账户认证模块端点（实现扩展）

### A1: POST /api/auth/register

- **方法**：POST
- **路径**：`/api/auth/register`
- **请求参数/请求体**：JSON body，`username`（字符串，必填）、`email`（字符串，必填）、`password`（字符串，必填）
- **成功响应**：`201 Created`，JSON：`{ "token": "...", "user": {...} }`；`user` 为 `{ id, username, email, display_name, bio, created_at }`，不含 `password`。
- **错误码**：400（参数无效）、409（username 或 email 已存在）

### A2: POST /api/auth/login

- **方法**：POST
- **路径**：`/api/auth/login`
- **请求参数/请求体**：JSON body，`username`（字符串，必填）、`password`（字符串，必填）
- **成功响应**：`200 OK`，JSON：`{ "token": "...", "user": {...} }`（`user` 不含 `password`）。
- **错误码**：400（参数无效）、401（用户名或密码错误）

### A3: POST /api/auth/logout

- **方法**：POST
- **路径**：`/api/auth/logout`
- **请求参数/请求体**：请求头 `Authorization: Bearer <token>`，无请求体
- **成功响应**：`200 OK`，JSON：`{ "logged_out": true }`；当前令牌立即失效
- **错误码**：401（未携带或携带无效/已过期令牌）

令牌说明：A1/A2 签发的令牌持久化在 `AuthToken` 表（仅存 SHA-256 摘要），有效期 7 天；详见 `docs/specs/12-auth-session.md`。

## 1. 物品模块端点

### E1: POST /api/items（FR-01 物品发布）

- **方法**：POST
- **路径**：`/api/items`
- **请求参数/请求体**：JSON body，`name`（字符串，必填）、`category`（字符串，必填）、`description`（字符串，可选）、`trade_method`（字符串，必填，枚举：自提 / 邮寄 / 线下交换）、**`province`、`city`、`district`、`street`（字符串或 null，**均可留空表示「不限」**；非空时必须逐级真实匹配，且填了下级必须填上级）**、`images`（数组，可选，每项为 `{ "url": "string" }`，单张图片≤5MB，仅支持 jpg/png）。
- **成功响应**：`201 Created`，JSON：创建的物品对象 `{ "id": 1, "name": "...", "status": "正常", "province": "...", "city": "...", "district": "...", "street": "..." }`（地区字段可能为 null）。
- **错误码**：400（参数无效；层级错配、未知地区、填下级缺上级）、401（未登录）、422（图片超过5MB或非 jpg/png）。
- **说明**：旧 `region` 字段**不再写入**（请求中携带会被忽略），仅存量数据保留用于详情页回显。

### E2: GET /api/items（FR-02 列表浏览、FR-05 关键词搜索）

- **方法**：GET
- **路径**：`/api/items`
- **请求参数**：查询参数 `page`（默认 1）、`per_page`（默认 20）、`category`（可选，筛选分类）、`q`（可选，关键词搜索，匹配名称或描述）、**`province`（可选，省级筛选）、`city`（可选，地级市筛选）、`district`（可选，区县级筛选）、`street`（可选，街道级筛选）**；四级参数逐级 AND 过滤，均可空。
- **成功响应**：`200 OK`，JSON：`{ "data": [物品对象], "page": 1, "per_page": 20, "total": 0 }`。物品对象含 `province`、`city`、`district`、`street`（可能为 null）与 `region`（存量回显）。
- **错误码**：400（无效分页参数）。
- **说明**：旧 `region` 查询参数**废弃并忽略**，地区筛选只走结构化字段。

### E3: GET /api/items/{id}（FR-03 详情查看）

- **方法**：GET
- **路径**：`/api/items/{id}`
- **请求参数**：路径参数 `id`（整数）。
- **成功响应**：`200 OK`，JSON：物品详情对象（名称、分类名称、描述、期望成交方式、状态、发布时间、图片列表）。
- **错误码**：404（物品不存在或已删除）、400（id 非法）。

### E4: PATCH /api/items/{id}（FR-04 编辑）

- **方法**：PATCH
- **路径**：`/api/items/{id}`
- **请求参数/请求体**：JSON body，可更新 `name`、`category`、`description`、`trade_method`、**`province`、`city`、`district`、`street`（均可置 null 表示「不限」）**。
- **权限**：仅物品发布者。
- **成功响应**：`200 OK`，JSON：更新后的物品对象（含结构化地区字段）。
- **错误码**：400（参数无效；合并后层级错配）、401（未登录）、403（非物品发布者）、404（物品不存在或已下架）。
- **说明**：地区为**部分更新**——未提供的层级沿用现有值，合并后整体校验，避免留下错配层级（例如仅把 `city` 改成不属于当前省的市会被拒绝）。旧 `region` 字段不再更新。

### E5: POST /api/items/{id}/archive（FR-04 下架）

- **方法**：POST
- **路径**：`/api/items/{id}/archive`
- **请求参数**：路径参数 `id`（整数）。
- **权限**：仅物品发布者。
- **成功响应**：`200 OK`，JSON：更新后的物品对象（`status: "已下架"`）。
- **错误码**：400（id 非法）、401（未登录）、403（非物品发布者）、404（物品不存在或已删除）、409（物品已下架）。

### E6: DELETE /api/items/{id}（FR-04 删除）

- **方法**：DELETE
- **路径**：`/api/items/{id}`
- **请求参数**：路径参数 `id`（整数）。
- **权限**：仅物品发布者。
- **成功响应**：`200 OK`，JSON：`"deleted": true`。
- **错误码**：400（id 非法）、401（未登录）、403（非物品发布者）、404（物品不存在或已删除）。

## 2. 交换与成交请求模块端点

### E7: POST /api/requests（FR-01 发起请求、FR-05 期望成交方式记录）

- **方法**：POST
- **路径**：`/api/requests`
- **请求参数/请求体**：JSON body，`target_item_id`（整数，必填）、`request_type`（字符串，必填，枚举：交换 / 成交）、`trade_method`（字符串，必填，枚举：自提 / 邮寄 / 线下交换）、`offered_item_id`（整数，交换请求必填，成交请求不得携带）。
- **成功响应**：`201 Created`，JSON：创建的请求对象 `{ "id": 1, "status": "待处理", "offered_item_id": 2 }`（成交请求的 `offered_item_id` 为 null）。
- **错误码**：400（参数无效；交换缺 `offered_item_id`；成交携带 `offered_item_id`；交换物等于目标物品）、401（未登录）、403（交换物不属于发起人）、404（目标物品或交换物不存在 / 目标物品状态非正常）、409（同一物品已存在待处理请求；交换物状态非正常）。

### E8: PATCH /api/requests/{id}（FR-05 期望成交方式记录）

- **方法**：PATCH
- **路径**：`/api/requests/{id}`
- **请求参数/请求体**：JSON body，`trade_method`（字符串，必填，枚举：自提 / 邮寄 / 线下交换）。
- **权限**：仅请求发起人。
- **成功响应**：`200 OK`，JSON：更新后的请求对象。
- **错误码**：400（参数无效）、401（未登录）、403（非请求发起人）、404（请求不存在）、409（请求状态不是待处理）。

### E9: POST /api/requests/{id}/respond（FR-02 响应请求）

- **方法**：POST
- **路径**：`/api/requests/{id}/respond`
- **请求参数/请求体**：JSON body，`respond`（字符串，必填，枚举：accept / reject）。
- **权限**：仅目标物品的发布者。
- **成功响应**：`200 OK`，JSON：更新后的请求对象（`status: "已接受"` 或 `"已拒绝"`）。接受时请求状态变更与交易创建在同一事务内提交。
- **错误码**：400（respond 非法）、401（未登录）、403（非目标物品发布者）、404（请求不存在）、409（请求状态不是待处理；交换请求的交换物已不可用）。

### E10: POST /api/requests/{id}/cancel（FR-03 取消请求）

- **方法**：POST
- **路径**：`/api/requests/{id}/cancel`
- **请求参数**：路径参数 `id`（整数）。
- **权限**：仅请求发起人。
- **成功响应**：`200 OK`，JSON：更新后的请求对象（`status: "已取消"`）。
- **错误码**：400（id 非法）、401（未登录）、403（非请求发起人）、404（请求不存在）、409（请求状态不是待处理）。

### E11: GET /api/requests（FR-04 请求状态查询）

- **方法**：GET
- **路径**：`/api/requests`
- **请求参数**：查询参数 `page`（默认 1）、`per_page`（默认 20）、`status`（可选，过滤请求状态）。
- **成功响应**：`200 OK`，JSON：`{ "data": [请求对象], "page": 1, "per_page": 20, "total": 0 }`。请求对象字段：`{ id, from_user_id, target_item_id, offered_item_id, request_type, trade_method, status, created_at }`。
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
- **成功响应**：`200 OK`，JSON：更新后的交易对象（`status: "已完成"`）。同一事务内：目标物品与交换物（若有）置为已下架，其余涉及这两件物品的待处理请求置为已取消；提交后通知交易对方与被自动取消请求的发起人。
- **错误码**：400（id 非法）、401（未登录）、404（交易不存在）、409（交易未满足完成条件；交换请求的交换物已不可用）。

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

## 4. 消息通知 / 个人中心与评价模块端点

### E17: GET /api/notifications（FR-01 查询收件箱）

- **方法**：GET
- **路径**：`/api/notifications`
- **成功响应**：`200 OK`，JSON：`{ "data": [通知对象], "total": 0 }`。
- **通知对象**：`{ "id", "recipient_id", "actor_id", "event_type", "content", "related_type", "related_id", "is_read", "created_at" }`。`request_created` 与 `message` 通知的 `related_type` 为 `request`、`related_id` 为请求 ID；`trade_*` 通知的 `related_type` 为 `trade`。
- **错误码**：401（未登录）。

### E18: PATCH /api/notifications/{nid}/read（FR-02 标记已读）

- **方法**：PATCH
- **路径**：`/api/notifications/{nid}/read`
- **成功响应**：`200 OK`，JSON：更新后的通知对象。
- **错误码**：400（id 非法）、401（未登录）、403（非接收方）、404（通知不存在）。

### E19: POST /api/notifications/{nid}/reply（FR-05 回复通知）

- **方法**：POST
- **路径**：`/api/notifications/{nid}/reply`
- **请求参数/请求体**：JSON body，`content`（字符串，必填，非空，最长 1000 字符）。
- **权限**：通知接收方，且为该通知所属请求的线程参与者。
- **成功响应**：`201 Created`，JSON：消息对象（见 E28）。消息追加到通知所属请求的线程，对方收到 `message` 通知；不再产生 `reply` 通知。
- **错误码**：400（content 为空）、401（未登录）、403（非通知接收方或非线程参与者）、404（通知不存在或关联不到请求）、422（content 超过 1000 字符）。

### E20: GET /api/me（FR-01 获取当前资料）

- **方法**：GET
- **路径**：`/api/me`
- **成功响应**：`200 OK`，JSON：当前用户对象（id、username、email、display_name、bio、created_at；不含 password）。
- **错误码**：401（未登录）。

### E21: PATCH /api/me（FR-02 更新资料）

- **方法**：PATCH
- **路径**：`/api/me`
- **请求参数/请求体**：JSON body，可更新 `display_name`（字符串或 null，最长 64 字符）与 `bio`（字符串或 null，最长 255 字符）。
- **成功响应**：`200 OK`，JSON：更新后的用户对象。
- **错误码**：422（类型或长度错误）、401（未登录）。

### E22: GET /api/me/summary（FR-03 聚合视图）

- **方法**：GET
- **路径**：`/api/me/summary`
- **成功响应**：`200 OK`，JSON：`{ "items": [...], "requests": [...], "trades": [...] }`（items 为我发布的物品，requests 为我发起的请求，trades 为我参与的交易，均按各自列表规则排序）。

### E23: POST /api/trades/{id}/reviews（FR-01 对已完成交易评价）

- **方法**：POST
- **路径**：`/api/trades/{id}/reviews`
- **请求参数/请求体**：JSON body，`rating`（整数，必填，1–5）、`comment`（字符串或 null，可选）。
- **成功响应**：`201 Created`，JSON：评价对象（id、trade_id、reviewer_id、reviewee_id、rating、comment、created_at、reviewee_name）。
- **错误码**：400（评价自己）、401（未登录）、403（非交易参与者）、404（交易不存在）、409（交易未完成或重复评价）。

### E24: GET /api/users/{user_id}/reviews（FR-02 查看某用户的评价）

- **方法**：GET
- **路径**：`/api/users/{user_id}/reviews`
- **成功响应**：`200 OK`，JSON：`{ "data": [评价摘要], "total": 0 }`。
- **评价摘要**：`{ "id", "trade_id", "rating", "comment", "created_at", "reviewer_name" }`。
- **错误码**：400（user_id 非法）。

### E25: GET /api/users/{user_id}/trust（FR-03 查看信任度）

- **方法**：GET
- **路径**：`/api/users/{user_id}/trust`
- **成功响应**：`200 OK`，JSON：`{ "user_id", "avg_rating", "review_count" }`（avg_rating 保留一位小数，无评价时为 null）。
- **错误码**：400（user_id 非法）。

### E26: POST /api/items/{id}/images（FR-01 图片上传）

- **方法**：POST
- **路径**：`/api/items/{id}/images`
- **请求参数**：multipart/form-data，`image`（文件，必填）
- **权限**：仅物品发布者。
- **校验**：扩展名须为 jpg / png（不区分大小写）；大小 ≤ 5MB；文件内容须以对应格式的文件头开头（JPEG `FF D8 FF`、PNG `89 50 4E 47 0D 0A 1A 0A`）。
- **成功响应**：`201 Created`，JSON：更新后的物品对象（含新图片，URL 为 `/uploads/<文件名>`）。
- **错误码**：400（未提供文件）、401（未登录）、403（非物品发布者）、404（物品不存在或已下架/已删除）、422（扩展名非 jpg/png、文件头与扩展名不符或超过 5MB）

### E27: GET /api/requests/{id}/messages（FR-03 协商线程读取）

- **方法**：GET
- **路径**：`/api/requests/{id}/messages`
- **请求参数**：路径参数 `id`（整数，请求 ID）。
- **权限**：该请求的参与者（发起人或目标物品发布者）。
- **成功响应**：`200 OK`，JSON：`{ "data": [消息对象], "total": 0 }`，按 `created_at ASC, id ASC` 排序。消息对象：`{ "id", "request_id", "sender_id", "sender_name", "content", "created_at" }`。
- **错误码**：400（id 非法）、401（未登录）、403（非请求参与者）、404（请求不存在）。

### E28: POST /api/requests/{id}/messages（FR-04 协商线程发言）

- **方法**：POST
- **路径**：`/api/requests/{id}/messages`
- **请求参数/请求体**：路径参数 `id`（整数，请求 ID）；JSON body，`content`（字符串，必填，非空，最长 1000 字符）。
- **权限**：该请求的参与者。
- **成功响应**：`201 Created`，JSON：新消息对象；另一位参与者收到 `message` 通知（`related_type: "request"`）。
- **错误码**：400（content 为空）、401（未登录）、403（非请求参与者）、404（请求不存在）、422（content 超过 1000 字符）。

## 5. 错误码汇总

- `400` 参数无效（缺失必填字段、类型错误、分页参数非法）。
- `401` 未登录或未授权。
- `403` 已认证但无操作权限（非物品发布者、非请求发起人、非目标物品发布者、非通知接收方、非交易参与者）。
- `404` 资源不存在或已删除。
- `409` 状态冲突（非法状态迁移、重复待处理请求）。
- `422` 语义校验失败（图片格式或大小、资料字段长度、评分范围）。

## 6. 页面路由

本节定义 Web 应用（Flask + Jinja2 服务端渲染）的页面路由。页面路由返回 HTML，不属于 JSON API，不改变既有端点契约。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/` | 首页物品列表（名称/分类/发布时间，**行政区划四级联动筛选**（省/市/区县/街道，下拉由 `static/admin-divisions.js` 按需加载），关键词/分类筛选，分页：默认每页 20，支持 `page`/`per_page` 参数；旧 `region` 参数忽略） |
| GET | `/items/<int:item_id>` | 物品详情（名称/描述/分类/图片/期望成交方式/发布时间，**行政区划路径（省/市/区县/街道）或旧 region 文本回显**；不存在或已下架/已删除返回 404） |
| GET | `/items/new` | 发布表单页（**四级地区联动下拉，每级首项为「不限」**） |
| POST | `/items/new` | 提交新物品（form 可携带 `province`/`city`/`district`/`street`，**均可留空表示「不限」**；非空时按层级一致性校验），成功重定向到 `/items/<id>` |
| GET | `/items/mine` | 我的物品列表（仅当前用户发布的物品，含编辑/下架/删除入口） |
| GET | `/items/<int:item_id>/edit` | 编辑表单页（仅所有者且物品状态为正常，**含四级地区联动下拉并回填当前值**） |
| POST | `/items/<int:item_id>/edit` | 更新已所有者的物品字段（**name/category/trade_method/description/province/city/district/street**，地区四级均可留空，合并现有值后校验层级一致性），成功重定向到 `/items/<id>` |
| POST | `/items/<int:item_id>/archive` | 下架已所有者的物品，重定向到 `/items/mine` |
| POST | `/items/<int:item_id>/delete` | 删除已所有者的物品，重定向到 `/items/mine` |
| POST | `/items/<int:item_id>/request` | 针对该物品发起请求（需合法 request_type/trade_method；失败时回退到物品详情页并显示错误信息） |
| GET | `/login` | 登录表单页 |
| POST | `/login` | 提交登录（form：username/password），成功种下 HttpOnly Cookie 并重定向到 `/` |
| POST | `/logout` | 撤销 Cookie 中的令牌并清除 Cookie，重定向到 `/` |
| GET | `/register` | 注册表单页 |
| POST | `/register` | 提交注册（form：username/email/password），成功种下 HttpOnly Cookie（自动登录）并重定向到 `/` |
| GET | `/requests` | 请求列表（当前用户相关请求，支持 status 过滤） |
| POST | `/requests/<int:request_id>/respond` | 响应请求（form respond=accept|reject），成功重定向到 `/requests` |
| POST | `/requests/<int:request_id>/cancel` | 取消请求，成功重定向到 `/requests` |
| GET | `/requests/<int:request_id>/messages` | 协商线程（仅请求参与者；显示物品、交换物、类型、交付方式、请求与交易状态、消息与回复框） |
| POST | `/requests/<int:request_id>/messages` | 在线程中发言（form：content），成功重定向回线程页 |
| GET | `/trades` | 交易/订单列表（当前用户相关，支持 status 过滤） |
| GET | `/trades/<int:trade_id>` | 交易详情（状态流转、双方信息、完成/取消/评价入口） |
| POST | `/trades/<int:trade_id>/complete` | 确认完成，成功重定向到 `/trades` |
| POST | `/trades/<int:trade_id>/cancel` | 取消交易，成功重定向到 `/trades` |
| POST | `/trades/<int:trade_id>/review` | 提交对已完成交易的评价（form：rating/comment） |
| GET | `/me` | 个人中心（当前用户资料与聚合 summary） |
| POST | `/me` | 更新资料（form：display_name/bio），成功重定向到 `/me` |
| GET | `/notifications` | 当前用户站内消息列表 |
| POST | `/notifications/<int:nid>/read` | 标记通知已读 |
| POST | `/notifications/<int:nid>/reply` | 在通知所属请求的线程中发言（form：content），成功重定向到线程页 |
| GET | `/uploads/<filename>` | 已上传的物品图片（按上传目录提供，路径穿越返回 404） |

访问控制：API 只认 `Authorization: Bearer` 头，页面只认会话 Cookie（`idle_share_token`），二者是同一身份的不同传输方式；不存在 guest 账号。页面在 `web` 蓝图的 `before_request` 中按公开路由白名单判定（`/`、`/items/<id>`、`/uploads/<文件名>`、`/login`、`/register` 及其表单），其余路由未登录时 302 到 `/login`；页面路由中的业务错误由蓝图错误处理器渲染为 HTML 并保留状态码。交易详情页仅交易参与者可见。JSON API 与页面共用同一套权限校验（需求见 `docs/requirements/08-access-control.md`，设计见 `docs/specs/15-access-control.md`）：物品编辑 / 下架 / 删除 / 上传图片仅发布者（非所有者返回 403 / 页面错误 "Not the item owner"）；请求响应仅目标物品发布者，取消与修改期望成交方式仅请求发起人；通知标记已读仅接收方；协商线程仅请求参与者；交易完成 / 取消与评价按参与资格校验。校验顺序为 404 → 403 → 409。编辑仅允许状态为"正常"的物品。
