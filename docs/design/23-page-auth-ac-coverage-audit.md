# 23-page-auth-ac-coverage-audit — 页面鉴权验收覆盖审计

> 关联规范：`docs/requirements/07-auth-session.md` §4（AC-5~14）、`docs/design/19-demo-polish-adr.md`、
> `docs/design/20-multi-agent-collaboration-arch.md` §3、`CONTRIBUTING.md` §2–§4。
> 业务范围：页面线鉴权行为（`app/web.py` 的 `before_request` 白名单与 `APIError` 错误处理器及其测试）。
> 定位：验收差距审计与最小测试补强，不改动任何业务代码、模板、schema 或页面路由。

## 1. 审计方法

将 `07-auth-session.md` §4 的页面鉴权条款 AC-5~14（10 条）逐条对照 `tests/test_auth_session.py`、
`tests/test_access_control.py`、`tests/test_web_demo_polish.py` 的实际断言，区分「代码缺陷」、
「测试覆盖缺口」与「SRS 内部冲突」。

## 2. 结论

10 条验收标准对应的业务实现均正确；5 条覆盖充分，4 条存在测试覆盖缺口，1 条为历史遗留条款冲突：

| 编号 | 验收标准 | 现状 | 处理 |
|---|---|---|---|
| 07 AC-5 | Cookie 含 HttpOnly / SameSite=Lax，`/me` 含用户名 | 充分 | — |
| 07 AC-6 | 未登录 `GET /me` → 302 `/login` | 充分 | — |
| 07 AC-7 | 注册后 `/me` 显示用户名，登出后 302 | 充分 | — |
| 07 AC-8 | 页面动作错误路径返回 200 并渲染错误信息 | **SRS 内部冲突**：与同文档 FR-07「渲染 HTML 并保留状态码」及 `09` AC-13（403）矛盾；实现遵循 FR-07，返回 400/403/404 HTML 而非 200 | 审计文档标注，不改业务代码；建议后续修订 SRS 将该条对齐 FR-07 |
| 07 AC-9 | 未登录对任一页面写操作 → 302 `/login` 且数据不变 | **缺口**：白名单机制已实现，但无枚举式断言覆盖表单写操作与数据不变 | 补参数化测试，覆盖 15 个页面写端点 |
| 07 AC-10 | 未登录访问个人页 → 302；公开页 → 200 | **缺口**：无个人页 / 公开页完整清单断言，尤其 `/uploads/<文件名>` 白名单 | 补双清单测试 |
| 07 AC-11 | 页面 Bearer 无 Cookie → 302；API Cookie 无 Bearer → 401 | 充分 | — |
| 07 AC-12 | 无效或过期 Cookie 访问 `/me` → 302 | **部分缺口**：无效 Cookie 已覆盖，过期 Cookie 未覆盖 | 补过期 Cookie 测试 |
| 07 AC-13 | 登录用户访问他人交易详情 → 403 HTML | **缺口**：`trade_detail_page` 已实现 403，但无测试 | 补非参与者 403 HTML 测试 |
| 07 AC-14 | 页面业务错误返回 HTML 且状态码与 API 一致（401/400） | **部分缺口**：401（密码错误）已覆盖，400（发布物品缺名称）未覆盖 | 补 400 状态码一致性测试 |

## 3. 补强方案

仅新增测试，不改 `app/web.py`、模板与业务实现：

1. `tests/test_auth_session.py::test_anonymous_page_write_redirects_to_login_without_mutation`：
   参数化 15 个页面写端点，断言 302 → `/login` 且 Item / ExchangeRequest / Notification / Trade 计数不变。
2. `tests/test_auth_session.py::test_anonymous_personal_pages_redirect_and_public_pages_render`：
   断言 5 个个人页均 302 `/login`，5 个公开页（含 `/uploads/<文件名>`）均 200。
3. `tests/test_auth_session.py::test_expired_cookie_redirects_to_login`：
   将 AuthToken 置为过期后访问 `/me`，断言 302 `/login`。
4. `tests/test_auth_session.py::test_trade_detail_non_participant_returns_403_html`：
   构造已接受请求产生的交易，第三方登录访问 `/trades/<id>`，断言 403 且 HTML 含返回首页链接。
5. `tests/test_auth_session.py::test_page_create_item_missing_name_returns_400_html_matching_api`：
   登录后 `POST /items/new` 缺名称，断言 400 HTML 且与 API 同场景状态码一致。

## 4. 验收标准（本 PR）

- 新增测试全部 passed，全量 `pytest -q` 无 skipped、无失败。
- `flake8 app tests scripts` 零报错。
- `scripts/smoke_e2e.py` → `SMOKE PASSED (11 checks)`。
- 不触及 `app/web.py`、`app/db.py`、模板与 `.github/*`；不新增业务接口。

## 5. 风险与回滚

零业务行为变更；风险仅限测试运行时间小幅增加。回滚：`git revert <sha>`。
