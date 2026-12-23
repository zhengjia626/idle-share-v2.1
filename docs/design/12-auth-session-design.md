# 设计：认证会话（令牌落库 + Web Cookie 会话）

对应需求：`docs/requirements/07-auth-session.md`。

## 背景

- `app/auth.py` 用进程内字典 `_tokens` 保存令牌：重启即失效、多实例不共享、无过期、无登出。
- `app/web.py` 的 `current_user_id()` 只识别 `Authorization` 头；表单 `POST /login` 不携带令牌，登录后身份回退 guest（已复现：`GET /me` 显示 guest）。
- 页面动作错误路径调用 `_request_entries()` / `_trade_entries()` 时缺少 `user_id`，触发 `TypeError` → 500（已复现）。

## 决策

- **D-AUTH-1：令牌存储 = 数据库表 `AuthToken`**，仅存令牌 SHA-256 摘要（不存明文）。
- **D-AUTH-2：有效期 7 天**；`expires_at` 存 Unix 纪元秒（BIGINT），避免 SQLite / PostgreSQL 时间类型与时区差异。
- **D-AUTH-3：页面会话 = HttpOnly Cookie**（`SameSite=Lax`，`Path=/`，`Max-Age=7 天`）；不引入 Flask session / `SECRET_KEY`。`Secure` 由环境变量 `IDLE_SHARE_COOKIE_SECURE=1` 开启。
- **D-AUTH-4：页面身份优先级**：`Authorization` 头 > Cookie > guest；Cookie 无效或过期时回退 guest。
- **D-AUTH-5：页面错误路径补齐当前用户参数**（`_request_entries(current_user_id())` / `_trade_entries(current_user_id())`），返回 200 并渲染错误信息。

## 备选方案

| 决策项 | 备选 | 决策与理由 |
| --- | --- | --- |
| 令牌存储 | 进程内字典（现状） | 重启丢失、多实例不共享，淘汰 |
| 令牌存储 | JWT | 无法服务端撤销/登出，淘汰 |
| 令牌存储 | Flask 签名 session | 需共享 `SECRET_KEY`，无法服务端撤销；登出需求下不如数据库 |
| 令牌存储 | Redis | 引入额外依赖；当前规模数据库足够 |
| 页面会话 | localStorage + 前端脚本 | 需改前端，XSS 可窃取令牌；HttpOnly Cookie 更稳妥 |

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
- **页面 `POST /login` / `POST /register`**：成功后种 Cookie 并重定向 `/`（注册后自动登录）。

## 实现要点

- `app/auth.py`：`issue_token` 写入 AuthToken（签发前顺带清理已过期记录，避免表无限增长）；`resolve_token` 按摘要 + `expires_at > now` 查询；`revoke_token` 删除记录；`user_for_token` 返回用户字典；`bearer_token` 解析请求头；Cookie 工具 `set_session_cookie` / `clear_session_cookie`。
- `app/web.py`：`current_user_id()` 支持 Cookie；新增 `POST /logout`；导航栏上下文处理器注入 `nav_user`；错误路径补齐参数。
- `templates/base.html`：已登录显示用户名与「退出」表单，未登录显示「登录 / 注册」。
- 存量数据库：启动时 `CREATE TABLE IF NOT EXISTS AuthToken` 自动补齐。

## 兼容与影响

- API Bearer 契约不变；令牌校验由内存改为数据库。
- 升级后既有内存令牌失效，用户需重新登录。
- guest 回退行为不变。

## 验证

- `tests/test_auth_session.py`：重启后令牌有效、过期、登出、摘要存储、Cookie 属性、表单登录/注册/登出后的 `/me` 身份。
- `tests/test_web_action_errors.py`：页面动作错误路径返回 200 并渲染错误信息。
- `.venv/bin/python -m pytest -q` 与 `.venv/bin/python -m flake8 app tests scripts` 全绿。
