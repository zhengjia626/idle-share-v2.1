# 22-items-ac-coverage-audit — 物品线验收覆盖审计

> 关联规范：`docs/requirements/01-publish-browse.md` §4、`docs/requirements/07-auth-session.md` §4（AC-1~4）、
> `docs/requirements/08-access-control.md` §4（AC-1~2、AC-9~14）、`docs/design/20-multi-agent-collaboration-arch.md` §3、
> `CONTRIBUTING.md` §2–§4。
> 业务范围：物品线（`app/items.py`、`app/auth.py` 及其测试）。
> 定位：验收差距审计与最小测试补强，不改动任何业务代码、schema 或页面路由。

## 1. 审计方法

将物品线归属的 18 条可量化验收标准逐条对照 `tests/test_items.py`、`tests/test_auth.py`、
`tests/test_auth_session.py`、`tests/test_access_control.py` 的实际断言，区分「代码缺陷」与「测试覆盖缺口」：

- `01-publish-browse.md` §4 AC-1~6（6 条）：物品发布、图片上限与格式、列表分页、详情字段、下架、删除。
- `07-auth-session.md` §4 AC-1~4（4 条）：令牌重启持久化、过期、登出撤销、SHA-256 摘要。
  注：AC-5~14 为页面 Cookie 与页面路由行为，实现归属页面线 `app/web.py` 与模板，不在本 PR 改动范围。
- `08-access-control.md` §4 AC-1~2、AC-9~14（8 条）：物品管理权限、图片可访问与校验、路径穿越、存量 URL 规范化。

## 2. 结论

18 条验收标准对应的业务实现均已存在且逻辑正确；其中 16 条有充分断言覆盖，
2 条存在「代码已满足、但验收语义未被测试实际验证」的缺口：

| 编号 | 验收标准 | 现有测试状态 | 缺口 |
|---|---|---|---|
| 01 AC-3 | 列表分页每页 20 条 | `test_list_items_default_per_page` 仅断言 `per_page == 20` | 未验证超过 20 条时的实际分页边界（第 1 页 20 条、第 2 页余量、两页 ID 不相交、按创建时间降序） |
| 01 AC-2 | 单张图片≤5MB，且仅支持 jpg/png | `test_upload_item_image_too_large` 仅验证 `5MB+1` → 422；扩展名与内容签名由 08 AC-10/11 覆盖 | 未验证「恰好 5MB」这一上界合法值被接受（实现为 `len(data) > MAX_IMAGE_SIZE` → 422，边界应为包含） |

其余 16 条（含新物品首位、下架/删除后不出现、详情字段、令牌重启/过期/登出/摘要、非发布者 403 且数据不变、
图片可访问与 `nosniff` 头、大写扩展名、伪装内容拒收、路径穿越 404、存量 URL 规范化幂等）均有明确断言。

## 3. 补强方案

仅新增两条测试，不改业务代码：

1. `tests/test_items.py::test_list_items_paginates_at_twenty`：
   创建 21 个物品，断言第 1 页 20 条、第 2 页 1 条、`total == 21`、两页 ID 不相交、第 1 页首条为最新创建物品。
2. `tests/test_items.py::test_upload_item_image_accepts_exactly_five_megabytes`：
   构造恰好 5MB 且 PNG 文件头合法的图片，断言上传 201、`images` 含 `/uploads/` 且 `GET` 返回完整字节。

## 4. 验收标准（本 PR）

- 新增 2 条测试全部 passed，全量 `pytest -q` 无 skipped、无失败。
- `flake8 app tests scripts` 零报错。
- `scripts/smoke_e2e.py` → `SMOKE PASSED (11 checks)`。
- 不触及 `app/db.py`、`app/web.py`、模板与 `.github/*`；不新增业务接口。

## 5. 风险与回滚

零业务行为变更；风险仅限测试运行时间增加（21 条物品创建 + 5MB 图片上传）。回滚：`git revert <sha>`。
