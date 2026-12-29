# 设计：请求级协商对话

需求见 `docs/requirements/04-notifications.md`。

## 背景

「回复通知」此前生成一条孤立的 `reply` 通知（`related_type = notification`，指向被回复的通知）：没有请求上下文、任何已登录用户都能回复任意通知、页面上看不到对话，也点不回相关物品。`request_created` 通知关联的是物品（`related_type = item`），无法直接定位到请求。

## 决策

- **D-MSG-1 线程挂在请求上**：新表 `Message`（`request_id`、`sender_id`、`content`、`created_at`）。每个请求一个线程，参与者为请求发起人与目标物品发布者；只有参与者可读可写（403），请求不存在 404。
- **D-MSG-2 通知回复 = 线程发言**：`POST /api/notifications/{nid}/reply` 与页面 `POST /notifications/<nid>/reply` 不再创建 `reply` 通知，而是反查通知所属请求、在其线程中追加消息并通知对方。回复者必须是通知接收方且为线程参与者，否则 403；通知关联不到请求则 404。响应体由通知对象改为消息对象。
- **D-MSG-3 新通知直接关联请求**：`request_created` 改为 `related_type = request`、`related_id = 请求 ID`；`message` 通知同样关联请求。交易类通知保持关联 `trade`，反查时经 `Trade.request_id` 定位。
- **D-MSG-4 通知 → 请求的反查规则**（`request_id_for_notification`）：
  - `request` → `related_id`（需存在）；
  - `trade` → `Trade.request_id`；
  - `notification` → 沿 `related_id` 逐层回溯被回复的通知，最多 10 层；
  - `item` → `actor_id` 对该物品最近的一条请求；
  - 其它或查不到 → 无上下文（不显示「查看协商」，回复返回 404）。
- **D-MSG-5 拒绝 / 取消后仍可发言**：线程只增不改，作为协商记录保留。
- **D-MSG-6 消息内容**：非空字符串，最长 1000 字符（空 → 400，超长 → 422）。
- **D-MSG-7 页面**：`/requests/<id>/messages` 显示目标物品、交换物、请求类型、交付方式、请求与交易状态、对方、消息列表与回复框；通知列表每条通知提供「查看协商」链接，请求列表每行提供「协商」入口。通知列表的请求 ID 批量反查（`request` / `trade` / `item` 各一次查询，历史 `notification` 链逐条回溯）。
- **D-MSG-8 通知发送**：发言后向另一位参与者发一条 `message` 通知；自己与自己（同一用户既是发起人又是发布者）不给自己发通知。

## 备选方案

| 备选 | 决策与理由 |
| --- | --- |
| 继续用通知承载对话（加 `thread_id`） | 事件通知与聊天消息混在一张表，排序与已读语义互相干扰 |
| 线程挂在物品上 | 同一物品的多条请求会串在一起；协商以请求为单位 |
| 回复通知时新建线程 | 通知回复只是入口，线程应始终是请求的那一个 |
| 为每条通知新增 `request_id` 列 | 存量通知仍需反查规则；统一反查函数更省事 |
| 消息编辑 / 删除、已读回执 | 超出单机演示范围 |

## 契约变更（详见 `02-api-contract.md`）

- E19：回复通知返回消息对象；新增 403（非通知接收方 / 非线程参与者）、404（通知不存在或关联不到请求）。
- 新增 E27 `GET /api/requests/{id}/messages`、E28 `POST /api/requests/{id}/messages`。
- 页面路由新增 `GET / POST /requests/<id>/messages`；`POST /notifications/<nid>/reply` 成功后重定向到线程页。
- `request_created` 通知的 `related_type` 由 `item` 改为 `request`。

## 验证

- `tests/test_negotiation.py`：线程读写与参与资格、内容校验、通知对方、通知回复（成功 / 非接收方 / 非参与者 / 无上下文）、反查规则（request / trade / 历史 item / 历史 reply 链）、拒绝与取消后发言、页面线程与入口。
- 回归：`tests/test_notifications.py` 的回复用例改为线程语义；`tests/test_web_login_required.py` 覆盖线程路由的匿名拦截。
- 冻结资产：迁移脚本仅补 `Message` 表名以维持守卫测试，不做新的兼容工作。
- 全量：`.venv/bin/python -m pytest -q`、`.venv/bin/flake8 app tests scripts`、`scripts/smoke_e2e.py`。
