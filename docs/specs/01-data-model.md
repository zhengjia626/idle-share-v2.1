# 数据模型

本文档基于 `docs/requirements/00-overview.md` 与三份 P0 模块 SRS（`01-publish-browse.md`、`02-exchange-request.md`、`03-transaction-order.md`）定义 MVP 数据模型。所有字段类型与约束以通用 SQL 类型为准；外键关系按主键 ID 引用。

## 1. 实体总览

| 实体 | 主键 | 说明 |
| --- | --- | --- |
| User | id | 用户身份（发布者与候选用户） |
| Category | id | 物品分类 |
| Item | id | 闲置物品 |
| ItemImage | id | 物品图片 |
| ExchangeRequest | id | 交换/成交请求 |
| Trade | id | 交易订单 |
| Notification | id | 站内消息 |
| Review | id | 交易评价 |
| AuthToken | id | 访问令牌（登录会话） |
| Message | id | 请求的协商消息 |

共 10 个实体。

## 2. 实体定义

### 2.1 User

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| id | INTEGER | 主键，自增 |
| username | VARCHAR(64) | NOT NULL，唯一 |
| email | VARCHAR(255) | NOT NULL，唯一 |
| display_name | VARCHAR(64) | NULL |
| bio | VARCHAR(255) | NULL |
| created_at | TIMESTAMP | NOT NULL，默认当前时间 |

外键：无。

说明：`display_name`/`bio` 是对已有数据库的补齐迁移（`ALTER TABLE User ADD COLUMN ...`，见 `app/db.py` 的 `_ensure_user_profile_columns`）。

### 2.2 Category

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| id | INTEGER | 主键，自增 |
| name | VARCHAR(64) | NOT NULL，唯一 |

外键：无。

### 2.3 Item

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| id | INTEGER | 主键，自增 |
| seller_id | INTEGER | NOT NULL，外键 → User.id |
| category_id | INTEGER | NOT NULL，外键 → Category.id |
| name | VARCHAR(128) | NOT NULL |
| description | TEXT | NULL |
| trade_method | VARCHAR(32) | NOT NULL，枚举：自提 / 邮寄 / 线下交换 |
| **province** | **VARCHAR(64)** | **NULL，省级行政区划名称（如「浙江省」）** |
| **city** | **VARCHAR(64)** | **NULL，地级市名称（如「杭州市」）** |
| **district** | **VARCHAR(64)** | **NULL，区县级名称（如「西湖区」）** |
| **street** | **VARCHAR(64)** | **NULL，街道/乡镇名称（如「文新街道」）** |
| **region** | **VARCHAR(64)** | **NULL，旧版自由文本地区（兼容存量，不再写入，仅回显）** |
| status | VARCHAR(16) | NOT NULL，枚举：正常 / 已下架 / 已删除 |
| created_at | TIMESTAMP | NOT NULL，默认当前时间 |

外键：seller_id → User.id；category_id → Category.id。

**索引建议（新增）：**
- `idx_item_province`：`CREATE INDEX idx_item_province ON Item(province);`
- `idx_item_city`：`CREATE INDEX idx_item_city ON Item(city);`
- `idx_item_district`：`CREATE INDEX idx_item_district ON Item(district);`
- `idx_item_street`：`CREATE INDEX idx_item_street ON Item(street);`

> **备注**：`province`/`city`/`district`/`street` 为 Issue #30 引入的标准行政区划结构化字段（设计见 `docs/adr/30-region-division-filter.md`）。**四级均可为 NULL**，全部为空表示「不限」；非空时必须逐级真实匹配（市属于所选省、区县属于所选市、街道属于所选区县），且填了下级必须填上级，由 `app/regions.py` 在服务端校验。旧 `region` 字段保留兼容存量数据，**不再写入、不再参与筛选**，详情页若无结构化字段则降级回显该文本。

### 2.4 ItemImage

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| id | INTEGER | 主键，自增 |
| item_id | INTEGER | NOT NULL，外键 → Item.id |
| url | VARCHAR(512) | NOT NULL |
| created_at | TIMESTAMP | NOT NULL，默认当前时间 |

外键：item_id → Item.id。

说明：上传文件（`POST /api/items/{id}/images`）的 `url` 为根相对路径 `/uploads/<文件名>`，由 `GET /uploads/<文件名>` 提供；URL 形式登记的图片仍为完整 URL。存量 `uploads/<文件名>` 记录在应用启动时规范化为 `/uploads/<文件名>`（`app/db.py` 的 `_normalize_item_image_urls`）。

### 2.5 ExchangeRequest

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| id | INTEGER | 主键，自增 |
| from_user_id | INTEGER | NOT NULL，外键 → User.id |
| target_item_id | INTEGER | NOT NULL，外键 → Item.id |
| offered_item_id | INTEGER | NULL，外键 → Item.id（仅交换请求：发起人提供的交换物） |
| request_type | VARCHAR(16) | NOT NULL，枚举：交换 / 成交 |
| trade_method | VARCHAR(32) | NOT NULL，枚举：自提 / 邮寄 / 线下交换 |
| status | VARCHAR(16) | NOT NULL，枚举：待处理 / 已接受 / 已拒绝 / 已取消 |
| created_at | TIMESTAMP | NOT NULL，默认当前时间 |

外键：from_user_id → User.id；target_item_id → Item.id；offered_item_id → Item.id。

同一目标物品 + 同一发起人，同一时刻最多允许一条 `status = 待处理` 的请求。

说明：`offered_item_id` 随 `docs/requirements/02-exchange-request.md` 的类型语义新增，SQLite 存量库在应用启动时补列。存量交换请求该字段为 NULL，不做数据迁移，按「未指定交换物」展示并按原规则流转。

### 2.6 Trade

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| id | INTEGER | 主键，自增 |
| request_id | INTEGER | NOT NULL，外键 → ExchangeRequest.id |
| status | VARCHAR(16) | NOT NULL，枚举：待处理 / 已接受 / 已完成 / 已取消 |
| created_at | TIMESTAMP | NOT NULL，默认当前时间 |
| completed_at | TIMESTAMP | NULL |

外键：request_id → ExchangeRequest.id。

### 2.7 Notification

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| id | INTEGER | 主键，自增 |
| recipient_id | INTEGER | NOT NULL，外键 → User.id |
| actor_id | INTEGER | NOT NULL，外键 → User.id |
| event_type | VARCHAR(64) | NOT NULL |
| content | TEXT | NOT NULL |
| related_type | VARCHAR(32) | NOT NULL |
| related_id | INTEGER | NOT NULL |
| is_read | INTEGER | NOT NULL，默认 0 |
| created_at | TIMESTAMP | NOT NULL，默认当前时间 |

外键：recipient_id → User.id；actor_id → User.id。

说明：通知关联的请求按 `related_type` 反查（`request` 直接取 `related_id`，`trade` 经 `Trade.request_id`，历史 `notification` 逐层回溯，历史 `item` 取 actor 对该物品最近的请求），规则见 `docs/requirements/04-notifications.md` §5。

### 2.8 Review

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| id | INTEGER | 主键，自增 |
| trade_id | INTEGER | NOT NULL，外键 → Trade.id |
| reviewer_id | INTEGER | NOT NULL，外键 → User.id |
| reviewee_id | INTEGER | NOT NULL，外键 → User.id |
| rating | INTEGER | NOT NULL，CHECK 1-5 |
| comment | TEXT | NULL |
| created_at | TIMESTAMP | NOT NULL，默认当前时间 |

外键：trade_id → Trade.id；reviewer_id → User.id；reviewee_id → User.id。

唯一约束：UNIQUE(trade_id, reviewer_id)，同一用户对同一交易只能评价一次。

### 2.9 AuthToken

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| id | INTEGER | 主键，自增 |
| user_id | INTEGER | NOT NULL，外键 → User.id |
| token_hash | VARCHAR(64) | NOT NULL，唯一（令牌 SHA-256 十六进制摘要，不存明文） |
| created_at | TIMESTAMP | NOT NULL，默认当前时间 |
| expires_at | BIGINT | NOT NULL（Unix 纪元秒） |

外键：user_id → User.id。

说明：登录会话表（见 `docs/specs/12-auth-session.md`）；存量数据库在应用启动时通过 `CREATE TABLE IF NOT EXISTS` 自动补齐。

### 2.10 Message

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| id | INTEGER | 主键，自增 |
| request_id | INTEGER | NOT NULL，外键 → ExchangeRequest.id |
| sender_id | INTEGER | NOT NULL，外键 → User.id |
| content | TEXT | NOT NULL（非空，最长 1000 字符，应用层校验） |
| created_at | TIMESTAMP | NOT NULL，默认当前时间 |

外键：request_id → ExchangeRequest.id；sender_id → User.id。

说明：请求的协商线程（见 `docs/specs/17-negotiation-thread.md`），只有请求发起人与目标物品发布者可读写；存量数据库在应用启动时通过 `CREATE TABLE IF NOT EXISTS` 自动补齐。

## 3. 关系与约束

- User 1:N Item（通过 seller_id）。
- Category 1:N Item。
- Item 1:N ItemImage（通过 item_id）。
- User 1:N ExchangeRequest（通过 from_user_id）。
- Item 1:1 ExchangeRequest（通过 target_item_id，MVP 约束）。
- Item 1:N ExchangeRequest（通过 offered_item_id，仅交换请求）。
- ExchangeRequest 1:0..1 Trade（通过 request_id）。
- User 1:N AuthToken（通过 user_id）。
- ExchangeRequest 1:N Message（通过 request_id）。
- User 1:N Message（通过 sender_id）。
- 状态机约束（见 `02-api-contract.md`）：ExchangeRequest 状态机为 待处理 → 已接受/已拒绝/已取消；Trade 状态机为 待处理 → 已接受/已取消，或 已接受 → 已完成/已取消。

## 4. 索引建议

- `Item(seller_id)`：查询"我发布的物品"。
- `Item(category_id)`：分类筛选。
- `Item(status)`：列表默认过滤正常状态。
- `ItemImage(item_id)`：查询物品图片。
- `ExchangeRequest(from_user_id)`：查询"我发起的请求"。
- `ExchangeRequest(target_item_id)`：查询"针对某物品的请求"。
- `ExchangeRequest(offered_item_id)`：查询"以某物品为交换物的请求"。
- `ExchangeRequest(status)`：状态筛选。
- `Trade(request_id)`：查询交易。
- `Trade(status)`：交易状态筛选。
- `Review(trade_id)`：查询某交易的评价。
- `Review(reviewee_id)`：查询某用户收到的评价。
- `AuthToken(token_hash)`：令牌校验（唯一索引）。
- `AuthToken(user_id)`：查询某用户的会话。
- `Message(request_id)`：查询某请求的协商线程。
