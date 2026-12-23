# SRS：认证会话（登录态持久化与登出）

## 1. 模块目标与范围

本模块补齐模块 5（个人中心与账户）中「注册登录」用户故事的会话能力：注册/登录签发的访问令牌持久化（跨进程、跨重启有效，支持过期与登出），Web 页面端通过 HttpOnly Cookie 维持登录态。

现状缺陷（已复现）：

- 令牌存于进程内存（`app/auth.py` 的 `_tokens`）：重启即失效、多实例不共享（阻塞多实例部署演进）、无过期、无登出。
- 表单 `POST /login` 成功后不携带令牌，`GET /me` 身份回退为 guest（Web 登录不可用）。
- 页面动作错误路径（请求响应/取消、交易完成/取消）调用列表函数时缺少当前用户参数，触发 `TypeError` → 500。

范围：令牌签发/校验/撤销、页面 Cookie 会话、登出、页面错误路径修复；API Bearer 契约保持不变。

## 2. 用户角色

- 注册用户（API Bearer 令牌 / 页面 Cookie）
- 匿名访客（页面端回退 guest，既有行为不变）

## 3. 功能需求

- **FR-01 令牌签发与持久化**：注册/登录成功后签发随机令牌（64 位十六进制），服务端仅存其 SHA-256 摘要（AuthToken 表：`user_id`、`token_hash`、`created_at`、`expires_at`），有效期 7 天。
- **FR-02 令牌校验**：请求携带令牌时按摘要查询且未过期则视为登录用户；否则 API 返回 401，页面回退 guest。
- **FR-03 登出**：撤销当前令牌（删除 AuthToken 记录）。API：`POST /api/auth/logout`；页面：`POST /logout`（同时清除 Cookie）。
- **FR-04 Web Cookie 会话**：表单 `POST /login`、`POST /register` 成功后种下 HttpOnly Cookie（SameSite=Lax，Path=/，Max-Age=7 天）；页面端身份优先级：Authorization 头 > Cookie > guest。
- **FR-05 导航栏登录态**：页面导航栏对已登录用户显示用户名与「退出」入口，对未登录用户显示「登录 / 注册」入口。

## 4. 可量化验收标准

1. 同一 token 在应用重启（同一数据库文件新建 app 实例）后访问受保护接口 → 200。
2. 过期 token 访问受保护接口 → 401。
3. `POST /api/auth/logout` 后原 token 访问受保护接口 → 401；未携带或携带无效 token 登出 → 401。
4. `AuthToken.token_hash` 为 64 位十六进制 SHA-256 摘要，且不等于明文 token。
5. 表单 `POST /login` 成功后：响应 `Set-Cookie` 含 `HttpOnly` 与 `SameSite=Lax`；`GET /me` 页面包含该用户名。
6. 未登录访问 `GET /me` 仍显示 guest（既有行为）。
7. 表单 `POST /register` 成功后 `GET /me` 显示新用户名；`POST /logout` 后 `GET /me` 回退 guest。
8. 页面动作错误路径（请求不存在、respond 值非法、交易不存在）返回 200 并渲染错误信息，不返回 500。

## 5. 数据需求

- AuthToken 表（见 `docs/design/01-data-model.md` 2.9）；存量数据库在应用启动时通过 `CREATE TABLE IF NOT EXISTS` 自动补齐。

## 6. 边界与约束

- 不做：刷新令牌、多端会话管理、记住我、密码找回。
- 匿名访客仍共享 guest 账号（既有行为，本模块不变更）。
- Cookie 的 `Secure` 标志默认关闭（默认 HTTP 部署），由环境变量 `IDLE_SHARE_COOKIE_SECURE=1` 开启。
- 升级后既有内存令牌失效，用户需重新登录。
