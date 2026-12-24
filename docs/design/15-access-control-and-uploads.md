# 设计：访问控制与图片上传

需求见 `docs/requirements/08-access-control.md`。

## 背景

页面层已按所有权 / 参与资格校验（`02-api-contract.md` 第 6 节），但 JSON API 的服务函数只校验资源存在与状态，未校验操作者：

- `PATCH /api/items/{id}`、`POST /api/items/{id}/archive`、`DELETE /api/items/{id}`、`POST /api/items/{id}/images`：任意已登录用户可编辑 / 下架 / 删除 / 上传他人物品（违反 `01-publish-browse.md` FR-04「校验操作权限」）。
- `POST /api/requests/{id}/respond`：任意已登录用户可接受 / 拒绝他人请求（接受时还会创建交易）。
- `POST /api/requests/{id}/cancel`、`PATCH /api/requests/{id}`：任意已登录用户可取消 / 改写他人请求。
- 页面 `POST /notifications/{nid}/read`：未校验接收方（API 的 E18 已校验）。

图片上传另有两个缺陷：

- 上传后写入的 URL 为 `uploads/<文件名>`，但应用没有 `/uploads/...` 路由，图片在任何页面都无法显示。
- 校验只看文件名扩展名（区分大小写），且 `file.read()` 先整体读入再判断大小，超大文件会占满内存。

## 决策

- **D-AC-1 物品管理仅发布者**：在 `app/items.py` 的服务函数内统一校验 `Item.seller_id` 等于当前用户；非发布者 403。校验顺序：404（不存在）→ 403（非发布者）→ 409（状态不允许）。页面 `_owned_item_row` 与 API 共用同一个 `owned_item_row`。
- **D-AC-2 请求操作按角色**：响应（接受 / 拒绝）仅目标物品发布者；取消、修改期望成交方式仅请求发起人；其他用户 403。`set_request_status(request_id, new_status, user_id)` 接收用户 ID，API 与页面共用同一校验。校验顺序：404 → 403 → 409（权限先于状态，避免向无权者暴露资源状态）。
- **D-AC-3 页面按钮按角色显示**：`_request_entries` 在批量查询目标物品时一并取出 `seller_id`，为每条请求标注 `can_respond` / `can_cancel`，模板据此渲染入口。
- **D-AC-4 页面通知已读补接收方校验**：与 API E18 一致，非接收方在通知列表页显示错误信息，通知不变。
- **D-AC-5「拒绝」按钮修正**：原模板用两个同名 hidden 字段 `respond=accept` / `respond=reject`，点「拒绝」也会提交 `accept`（取首个值）。改为 `button[name=respond][value=accept|reject]`，只提交被点击按钮的值。
- **D-UP-1 上传 URL 根相对化 + 静态路由**：URL 记为 `/uploads/<uuid>.<ext>`；新增 `GET /uploads/<path:filename>`，用 `send_from_directory`（防路径穿越）返回文件，`max_age` 30 天（文件名为随机 UUID，内容不变），并加 `X-Content-Type-Options: nosniff`。
- **D-UP-2 上传校验三段式**：扩展名（不区分大小写，仅 jpg / png）→ 大小（`read(MAX_IMAGE_SIZE + 1)` 有界读取，超限 422）→ 文件头签名（JPEG `FF D8 FF`、PNG `89 50 4E 47 0D 0A 1A 0A`，不符 422）。校验全部通过后才落盘、入库。
- **D-UP-3 存量 URL 规范化**：`init_db` 增加幂等 `UPDATE ItemImage SET url = '/' || url WHERE url LIKE 'uploads/%'`（`||` 在 SQLite 与 PostgreSQL 通用；`PgDbProxy` 会转义字面 `%`）。

## 备选方案

| 备选 | 决策与理由 |
| --- | --- |
| 页面与 API 各自校验 | 易漂移；本轮统一到服务函数，页面只传入当前用户 |
| 引入 RBAC / 权限框架 | 资源所有权规则简单，框架成本高于收益 |
| 用 Pillow 解码校验图片 | 新增依赖；文件头签名足以拦截伪装扩展名，配合 `nosniff` 防止浏览器按 HTML 解析 |
| 路由用 `<string:filename>` | `send_from_directory` 已防穿越；`path` 兼容后续子目录 |
| 上传文件改存对象存储 | 多实例演进方向（`14-wsgi-deployment.md` D-WSGI-5 列为后续），本轮仍用共享卷 |
| 删除物品时清理已上传文件 | 不在本轮范围（需求 08 §6） |

## 契约变更（详见 `02-api-contract.md`）

- E4 / E5 / E6 / E26：新增 403（非物品发布者）。
- E8：新增 403（非请求发起人）；E9：新增 403（非目标物品发布者）；E10：新增 403（非请求发起人）。
- E26：图片 URL 为 `/uploads/<文件名>`；校验扩展名 + 大小 + 文件头签名。
- 页面路由新增 `GET /uploads/<filename>`。
- 错误码汇总新增 `403`（已认证但无操作权限）。

## 验证

- 单测 `tests/test_access_control.py`：物品 / 请求的越权操作（403 且数据不变）、页面按钮按角色显示、页面「拒绝」、页面通知已读越权、上传后可访问、伪装扩展名、大写扩展名、路径穿越、存量 URL 规范化。
- 回归：`tests/test_items.py`（上传用真实 PNG 文件头，URL 前缀改为 `/uploads/`）、`tests/test_web_action_errors.py`（越权响应提示语改为 `Only the item owner can respond to this request`）。
- 全量：`.venv/bin/python -m pytest -q`、`.venv/bin/flake8 app tests scripts`、`scripts/smoke_e2e.py`。
- 真实 PostgreSQL 端到端验证由 CI `postgres-e2e` job 覆盖（`postgres:16` + `scripts/pg_e2e_smoke.py`，详见 `13-postgres-compat-fix.md`）；D-UP-3 的 `||` 拼接为标准 SQL，PG 初始化路径已执行该语句，但 CI 冒烟未专门构造存量 `uploads/` URL 数据校验结果。
