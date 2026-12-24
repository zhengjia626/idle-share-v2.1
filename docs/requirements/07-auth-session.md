# SRS：认证会话（登录态持久化、统一身份与登录要求）

## 1. 模块目标与范围

本模块覆盖模块 5（个人中心与账户）中「注册登录」用户故事的会话能力：注册/登录签发的访问令牌持久化（跨重启有效，支持过期与登出），Web 页面端通过 HttpOnly Cookie 维持登录态；并统一 API 与 Web 的身份语义——不存在 guest 账号，页面写操作与个人页面一律要求登录。

历史缺陷（均已修复）：

- 令牌存于进程内存：重启即失效、无过期、无登出。
- 表单 `POST /login` 成功后不携带令牌，`GET /me` 身份回退为 guest（Web 登录不可用）。
- 页面动作错误路径（请求响应/取消、交易完成/取消）调用列表函数时缺少当前用户参数，触发 `TypeError` → 500。
- 匿名访客共享 guest 账号，可发布物品、发起请求、响应与取消。

范围：令牌签发/校验/撤销、页面 Cookie 会话、登出、页面登录要求与公开路由白名单、页面错误以 HTML 呈现；API Bearer 契约保持不变。

## 2. 用户角色

- 注册用户：API 携带 Bearer 令牌；页面携带会话 Cookie。两者是同一身份的不同传输方式。
- 匿名访客：没有身份。只能浏览公开页面；任何写操作与个人页面都要求先登录。

## 3. 功能需求

- **FR-01 令牌签发与持久化**：注册/登录成功后签发随机令牌（64 位十六进制），服务端仅存其 SHA-256 摘要（AuthToken 表：`user_id`、`token_hash`、`created_at`、`expires_at`），有效期 7 天。
- **FR-02 令牌校验（API）**：请求携带 Bearer 令牌时按摘要查询且未过期则视为登录用户；否则返回 401（JSON）。API 只认 `Authorization` 头，不读 Cookie。
- **FR-03 登出**：撤销当前令牌（删除 AuthToken 记录）。API：`POST /api/auth/logout`；页面：`POST /logout`（同时清除 Cookie）。
- **FR-04 Web Cookie 会话**：表单 `POST /login`、`POST /register` 成功后种下 HttpOnly Cookie（SameSite=Lax，Path=/，Max-Age=7 天）。页面只认 Cookie，不读 `Authorization` 头；Cookie 缺失、无效或过期即视为未登录。
- **FR-05 导航栏登录态**：页面导航栏对已登录用户显示用户名与「退出」入口，对未登录用户显示「登录 / 注册」入口。
- **FR-06 页面登录要求**：输入：页面请求。处理：在 `web` 蓝图统一的 `before_request` 中按公开路由白名单判定——白名单内（首页、物品详情、上传图片、登录页与注册页及其表单）放行；其余路由（全部写操作与个人页面）未登录时重定向到 `/login`（302），不进入服务层。输出：页面响应。
- **FR-07 页面错误以 HTML 呈现**：输入：页面路由中抛出的业务错误（含服务层的 400/401/403/404/409）。处理：由 `web` 蓝图错误处理器渲染 HTML 页面并保留状态码。输出：HTML 错误页，不返回 JSON。
- **FR-08 交易详情仅参与者可见**：登录用户访问 `/trades/<id>` 时，非交易参与者返回 403（HTML）。

## 4. 可量化验收标准

1. 同一 token 在应用重启（同一数据库文件新建 app 实例）后访问受保护接口 → 200。
2. 过期 token 访问受保护接口 → 401。
3. `POST /api/auth/logout` 后原 token 访问受保护接口 → 401；未携带或携带无效 token 登出 → 401。
4. `AuthToken.token_hash` 为 64 位十六进制 SHA-256 摘要，且不等于明文 token。
5. 表单 `POST /login` 成功后：响应 `Set-Cookie` 含 `HttpOnly` 与 `SameSite=Lax`；`GET /me` 页面包含该用户名。
6. 未登录访问 `GET /me` → 302，Location 为 `/login`。
7. 表单 `POST /register` 成功后 `GET /me` 显示新用户名；`POST /logout` 后 `GET /me` → 302 到 `/login`。
8. 页面动作错误路径（请求不存在、respond 值非法、交易不存在）返回 200 并渲染错误信息，不返回 500。
9. 未登录对任一页面写操作（发布物品、发起请求、响应/取消请求、完成/取消交易、评价、标记已读、回复、更新资料）→ 302 到 `/login`，且数据不变。
10. 未登录访问个人页面（`/me`、`/items/mine`、`/requests`、`/trades`、`/notifications`）→ 302 到 `/login`；公开页面（`/`、`/items/<id>`、`/uploads/<文件名>`、`/login`、`/register`）→ 200。
11. 页面请求携带 `Authorization: Bearer <token>` 但无 Cookie → 视为未登录（302 到 `/login`）；API 请求携带 Cookie 但无 Bearer 头 → 401。
12. 无效或过期 Cookie 访问 `/me` → 302 到 `/login`。
13. 登录用户访问他人交易详情 → 403，响应为 HTML。
14. 页面路由触发的业务错误（登录密码错误、发布物品缺名称）返回 HTML，状态码与 API 一致（401 / 400）。

## 5. 数据需求

- AuthToken 表（见 `docs/design/01-data-model.md` 2.9）；存量数据库在应用启动时通过 `CREATE TABLE IF NOT EXISTS` 自动补齐。

## 6. 边界与约束

- 不做：刷新令牌、多端会话管理、记住我、密码找回、CSRF 令牌、登录限流。
- 不存在 guest 账号；存量 guest 用户及其数据不做迁移或清理。
- Cookie 的 `Secure` 标志默认关闭（默认 HTTP 部署），由环境变量 `IDLE_SHARE_COOKIE_SECURE=1` 开启。
- 登录成功后统一回到首页，不跳回原请求页面。
