# 24-me-ac-coverage-audit — 个人中心验收覆盖审计与全仓矩阵

> 关联规范：`docs/requirements/05-me.md` §4、`docs/requirements/09-demo-polish.md` §4、
> `docs/requirements/08-access-control.md` §4（AC-3~8）、`docs/design/20-multi-agent-collaboration-arch.md` §3、
> `CONTRIBUTING.md` §2–§4。
> 业务范围：交易线个人中心（`app/me.py` 及其测试）；不含业务代码、schema 与页面路由改动。

## 1. 05-me 验收覆盖结论

`05-me.md` §4 共 3 条可量化验收标准，实现均正确：

| 编号 | 验收标准 | 现有覆盖 | 结论 |
|---|---|---|---|
| AC-1 | `GET /api/me` 响应不含 `password` | `test_get_me_returns_profile_without_password` | 充分 |
| AC-2 | `display_name` > 64 或 `bio` > 255 → 422 | `test_patch_me_display_name_too_long`、`test_patch_me_bio_too_long`、`test_patch_me_*_invalid_type` | 超限与类型已覆盖；FR-02 明文规定的「恰好 64 / 255 合法」与「null 清空」未覆盖 |
| AC-3 | `summary` 中 items/requests/trades 与列表接口一致 | `test_get_me_summary_returns_three_sections`、`test_summary_matches_list_interfaces`、`test_get_me_*_client` | 充分 |

补强 2 条边界测试，不改业务代码：

1. `tests/test_me.py::test_patch_me_accepts_exact_max_lengths`：64 字符 `display_name` 与 255 字符 `bio` → 200 且回读一致。
2. `tests/test_me.py::test_patch_me_accepts_null_fields`：先写非空值，再 PATCH 为 `None` → 200 且回读为 `None`。

## 2. 其余需求复核结论（无缺口，不制造改动）

| 需求 | 可量化 AC | 复核结果 |
|---|---|---|
| `09-demo-polish.md` | AC-1~13 | `tests/test_web_demo_polish.py` 14 个测试逐条对应，覆盖充分 |
| `08-access-control.md` | AC-3~8（请求角色权限、404、页面按钮、拒绝按钮、页面通知已读） | `tests/test_access_control.py` 已有参数化与页面动作断言，覆盖充分 |

## 3. 全仓 AC 覆盖矩阵（00~09）

| 需求文档 | 审计文档 / 补强 PR | 状态 |
|---|---|---|
| `01-publish-browse.md` | `docs/design/22-items-ac-coverage-audit.md`（PR #10 已合并） | 6/6 AC 实现与断言充分 |
| `02-exchange-request.md` | `docs/design/21-negotiation-ac-coverage-audit.md`（PR #9 已合并） | 9/9 AC 实现与断言充分 |
| `03-transaction-order.md` | `docs/design/22-trade-ac-coverage-audit.md`（并行任务 PR #11） | 7/7 AC 实现与断言充分 |
| `04-notifications.md` | `docs/design/21-negotiation-ac-coverage-audit.md`（PR #9 已合并） | 12/12 AC 实现与断言充分 |
| `05-me.md` | 本文档（本 PR） | 3/3 AC 实现与断言充分（补 FR-02 边界） |
| `06-reviews.md` | `docs/design/22-trade-ac-coverage-audit.md`（并行任务 PR #11） | 6/6 AC 实现与断言充分 |
| `07-auth-session.md` | `docs/design/23-page-auth-ac-coverage-audit.md`（PR #12 已合并） | AC-1~7、9~14 实现与断言充分；**AC-8 为历史条款冲突，待修订 SRS** |
| `08-access-control.md` | 01/02/04 审计 + 本文档 §2 | 14/14 AC 实现与断言充分 |
| `09-demo-polish.md` | 本文档 §2 | 13/13 AC 实现与断言充分 |

**唯一待修订项**：`07-auth-session.md` §4 AC-8 要求页面动作错误路径返回 200，与同文档 FR-07「渲染 HTML 并保留状态码」及 `09` AC-13（403）矛盾；现行实现遵循 FR-07。该问题属 SRS 文本维护，需人工决策后修订，本轮审计链不改业务行为。

## 4. 验收标准（本 PR）

- 新增 2 条测试全部 passed，全量 `pytest -q` 无 skipped、无失败。
- `flake8 app tests scripts` 零报错。
- `scripts/smoke_e2e.py` → `SMOKE PASSED (11 checks)`。
- 不触及 `app/db.py`、`app/web.py`、模板与 `.github/*`；不新增业务接口。

## 5. 风险与回滚

零业务行为变更；风险仅限测试运行时间小幅增加。回滚：`git revert <sha>`。
