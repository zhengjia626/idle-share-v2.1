# SRS：站内消息通知

## 1. 模块目标与范围

本模块支持用户接收站内通知、标记已读、回复通知。事件由交易相关操作自动触发（请求创建/响应、交易完成/取消等），MVP 范围内不做外部推送，通知以站内记录呈现。每个通知只属于接收方，只有接收方可标记已读。

## 2. 用户角色

- 接收方：收到通知的用户
- 操作者：通过回复创建新通知

## 3. 功能需求

- **FR-01 查询收件箱**：输入：当前用户 ID。处理：返回该用户收到的全部通知（不按已读状态过滤），按创建时间降序、ID 降序。输出：通知列表与总数。
- **FR-02 标记已读**：输入：通知 ID。处理：校验当前用户是该通知的接收方，将 `is_read` 置为 1。输出：更新后的通知。
- **FR-03 回复通知**：输入：通知 ID、回复内容（非空字符串）。处理：校验通知存在；创建一条新通知，接收方为原通知的 actor，actor 为当前用户，event_type 为 `reply`，related_type 为 `notification`，related_id 为原通知 ID，is_read 为 0。输出：新通知。

## 4. 可量化验收标准

1. `GET /api/notifications` 的 `data` 与 `total` 一致。
2. 非接收方 PATCH 已读返回 403，通知不变。
3. 回复创建的新通知接收方为原通知的 actor。
4. 通知列表按 `created_at DESC, id DESC` 排序。

## 5. 数据需求

- 实体 `Notification`：ID（自增整数）、接收方 ID（外键→User）、actor ID（外键→User）、event_type（字符串）、content（文本）、related_type（字符串）、related_id（整数）、is_read（整数，默认 0）、created_at（时间，默认当前时间）。

## 6. 边界与约束

- 不做：外部推送、通知置顶/删除。
- 已读标记幂等：重复 PATCH 已读不报错。
- 事件类型：`request_created`、`request_accepted`、`request_rejected`、`request_cancelled`、`trade_completed`、`trade_cancelled`、`reply`。

## 7. 依赖

- 依赖交换请求与交易模块：事件由其状态变化触发。
