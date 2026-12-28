# 21-negotiation-ac-coverage-audit — 协商线验收覆盖审计

> 关联规范：`docs/requirements/02-exchange-request.md` §4、`docs/requirements/04-notifications.md` §4、
> `docs/design/20-multi-agent-collaboration-arch.md` §3、`CONTRIBUTING.md` §2–§4。
> 业务范围：协商线（`app/requests.py`、`app/messages.py`、`app/notifications.py` 及其测试）。
> 定位：验收差距审计与最小测试补强，不改动任何业务代码、schema 或页面路由。

## 1. 审计方法

将 `02-exchange-request.md` §4（AC-1~9）与 `04-notifications.md` §4（AC-1~12）共 21 条可量化验收标准，
逐条对照 `tests/test_requests.py`、`tests/test_negotiation.py`、`tests/test_notifications.py`、
`tests/test_swap_deal.py` 的实际断言，区分「代码缺陷」与「测试覆盖缺口」。

## 2. 结论

21 条验收标准对应的业务实现均已存在且逻辑正确；其中 19 条有充分断言覆盖，
2 条存在「代码已满足、但验收语义未被测试实际验证」的缺口：

| 编号 | 验收标准 | 现有测试状态 | 缺口 |
|---|---|---|---|
| 02 AC-1 | 请求列表分页每页 20 条 | `test_list_requests_structure` 仅断言 `per_page == 20` | 未验证超过 20 条时的实际分页边界（第 1 页 20 条、第 2 页余量、两页无重叠） |
| 04 AC-8 | 非通知接收方或非线程参与者回复通知 → 403，线程不变 | `test_reply_requires_recipient` 仅覆盖「非通知接收方」 | 未覆盖「是通知接收方、但不是该请求线程参与者」分支（`reply_to_notification` → `post_message` → `require_participant`） |

其余 19 条（含交换物校验、存量请求兼容、通知排序、回复不产生 `reply` 通知、拒绝/取消后仍可发言、
协商页面上下文等）均有明确断言，详见对应测试文件。

## 3. 补强方案

仅新增两条测试，不改业务代码：

1. `tests/test_requests.py::test_list_requests_paginates_at_twenty`：
   创建 21 个物品与 21 条请求，断言第 1 页 20 条、第 2 页 1 条、`total == 21`、两页 ID 不相交。
2. `tests/test_negotiation.py::test_reply_by_recipient_not_participant_returns_403`：
   构造一份发给 `outsider`、但关联到 `seller`/`requester` 请求的通知，
   断言 `outsider` 回复 → 403 且线程仍为空。

## 4. 验收标准（本 PR）

- 新增 2 条测试全部 passed，全量 `pytest -q` 无 skipped、无失败。
- `flake8 app tests scripts` 零报错。
- `scripts/smoke_e2e.py` → `SMOKE PASSED (11 checks)`。
- 不触及 `app/db.py`、`app/web.py`、模板与 `.github/*`；不新增业务接口。

## 5. 风险与回滚

零业务行为变更；风险仅限测试运行时间增加（21 条请求创建）。回滚：`git revert <sha>`。
