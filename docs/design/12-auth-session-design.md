# 设计：认证会话（令牌落库 + Web Cookie 会话 + 登录要求）

对应需求：`docs/requirements/07-auth-session.md`。

## 背景

- `app/auth.py` 曾用进程内字典保存令牌：重启即失效、无过期、无登出。
- `app/web.py` 的 `current_user_id()` 曾只识别 `Authorization` 头；表单 `POST /login` 不携带令牌，登录后身份回退 guest（已复现：`GET /me` 显示 guest）。
- 页面动作错误路径调用 `_request_entries()` / `_trade_entries()` 时缺少 `user_id`，触发 `TypeError` → 500（已复现）。
- 匿名访客共享 guest 账号（`get_guest_user_id`）：匿名可发布物品、发起请求、响应与取消，API 与页面的身份语义不一致（API 无令牌 401，页面回退 guest）。
- 页面路由中未被捕获的业务错误由应用级处理器以 JSON 返回（如登录密码错误返回 JSON 401）。

## 决策

- **D-AUTH-1：令牌存储 = 数据库表 `AuthToken`**，仅存令牌 SHA-256 摘要（不存明文）。
- **D-AUTH-2：有效期 7 天**；`expires_at` 存 Unix 纪元秒（BIGINT），避免时间类型与时区差异。
- **D-AUTH-3：页面会话 = HttpOnly Cookie**（`SameSite=Lax`，`Path=/`，`Max-Age=7 天`）；不引入 Flask session / `SECRET_KEY`。`Secure` 由环境变量 `IDLE_SHARE_COOKIE_SECURE=1` 开启。
- **D-AUTH-4：身份传输分离**：API 只认 `Authorization: Bearer`；页面只认 Cookie `idle_share_token`。无 guest 账号，Cookie 缺失 / 无效 / 过期即未登录。
- **D-AUTH-5：页面错误路径补齐当前用户参数**（`_request_entries(current_user_id())` / `_trade_entries(current_user_id())`），返回 200 并渲染错误信息。
- **D-AUTH-6：页面登录要求 = `web` 蓝图 `before_request` + 公开路由白名单**（`PUBLIC_WEB_ENDPOINTS`）。白名单外未登录直接 302 到 `/login`，请求不进入服务层；因此服务层不会对匿名页面请求抛 401。
- **D-AUTH-7：页面错误以 HTML 呈现**：`web` 蓝图注册 `APIError` 错误处理器，渲染 `error.html`（登录 / 注册表单错误回到各自表单）并保留状态码。API 蓝图不受影响，仍返回 JSON。
- **D-AUTH-8：交易详情仅参与者可见**：页面 `/trades/<id>` 与评价提交对非参与者返回 403。

## 备选方案

| 决策项 | 备选 | 决策与理由 |
| --- | --- | --- |
| 令牌存储 | 进程内字典（现状） | 重启丢失，淘汰 |
| 令牌存储 | JWT | 无法服务端撤销/登出，淘汰 |
| 令牌存储 | Flask 签名 session | 需共享 `SECRET_KEY`，无法服务端撤销；登出需求下不如数据库 |
| 页面会话 | localStorage + 前端脚本 | 需改前端，XSS 可窃取令牌；HttpOnly Cookie 更稳妥 |
| 页面身份 | 保留 `Authorization` 头 > Cookie | 页面与 API 语义分裂；Cookie 会话可用后头部兼容已无必要 |
| 匿名身份 | 保留 guest 账号 | 匿名可写、身份语义不一致；演示场景下直接要求登录更清晰 |
| 页面登录要求 | 每个视图各自判断 | 易漏；统一 `before_request` + 白名单一处维护 |
| 页面错误 | 沿用应用级 JSON 处理器 | 页面路由返回 JSON 不可读 |

## 数据模型

`AuthToken`（见 `docs/design/01-data-model.md` 2.9）：

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| id | INTEGER | 主键，自增 |
| user_id | INTEGER | NOT NULL，外键 → User.id |
| token_hash | VARCHAR(64) | NOT NULL，唯一（令牌 SHA-256 十六进制摘要） |
| created_at | TIMESTAMP | NOT NULL，默认当前时间 |
| expires_at | BIGINT | NOT NULL（Unix 纪元秒） |

## 接口

- **A3 `POST /api/auth/logout`**：Bearer token；成功 `200 {"logged_out": true}`；未携带或无效 token → 401。
- **页面 `POST /logout`**：撤销 Cookie 中的令牌并清除 Cookie，重定向 `/`。
- **页面 `POST /login` / `POST /register`**：成功后种 Cookie 并重定向 `/`（注册后自动登录）；失败时回到表单并显示错误（状态码与 API 一致）。

## 实现要点

- `app/auth.py`：`issue_token` 写入 AuthToken（签发前顺带清理已过期记录）；`resolve_token` 按摘要 + `expires_at > now` 查询；`revoke_token` 删除记录；`user_for_token` 返回用户字典；`bearer_token` 解析请求头；Cookie 工具 `set_session_cookie` / `clear_session_cookie`。
- `app/web.py`：`current_user()` 从 Cookie 解析登录用户（缓存到 `g.current_user`，匿名为 None）；`current_user_id()` 在未登录时抛 401（由蓝图处理器渲染 HTML）；`require_login_for_pages` 为蓝图 `before_request`；`render_page_error` 为蓝图 `APIError` 处理器；删除 `get_guest_user_id` 与页面对 `Authorization` 头的读取。
- `app/requests.py` / `app/trade.py`：`_notify` 以 `g.get("current_user")` 取 actor，匿名（None）时不发通知。
- `templates/base.html`：已登录显示用户名与「退出」表单，未登录显示「登录 / 注册」。
- `templates/error.html`：通用错误页；`login.html` / `register.html` 显示错误信息。
- 存量数据库：启动时 `CREATE TABLE IF NOT EXISTS AuthToken` 自动补齐。

## 兼容与影响

- API Bearer 契约不变；令牌校验由内存改为数据库，升级后既有内存令牌失效，用户需重新登录。
- guest 回退移除：匿名页面请求不再创建 guest 用户；存量 guest 用户及其数据保留不动（其数据仍可见，但无人可管理）。
- 页面请求不再接受 `Authorization` 头；页面测试改用表单登录。
- 页面写操作与个人页面未登录时 302 到 `/login`；交易详情页仅参与者可见。

## 验证

- `tests/test_auth_session.py`：重启后令牌有效、过期、登出、摘要存储、Cookie 属性、表单登录/注册/登出后的 `/me` 身份、页面忽略 Bearer 头、API 忽略 Cookie、登录失败渲染 HTML。
- `tests/test_web_login_required.py`：公开路由白名单、个人页面与全部写操作的匿名拦截（302 且数据不变）、他人交易详情 403。
- `tests/test_web_action_errors.py`：页面动作错误路径返回 200 并渲染错误信息。
- `.venv/bin/python -m pytest -q`、`.venv/bin/flake8 app tests scripts`、`scripts/smoke_e2e.py` 全绿。
