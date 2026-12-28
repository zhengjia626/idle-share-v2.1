# 27-items-auth-branch-coverage-audit — 物品线分支级覆盖补强

> 关联规范：`CONTRIBUTING.md` §2（文档先行）、§4（物品线文件所有权）；
> 关联文档：`docs/design/22-items-ac-coverage-audit.md`（验收语义审计）；
> 关联需求：`docs/requirements/01-publish-browse.md`、`docs/requirements/07-auth-session.md`。

## 1. 与 22 号文档的分工

`22-items-ac-coverage-audit.md` 处理的是**验收语义**：分页边界、5MB 上界这类「AC 已写、断言不到位」的缺口。
本文件处理**代码分支**：`app/items.py`、`app/auth.py` 中从未被执行的行，判断是否可经公开 API 触达，只补可达分支。

## 2. 审计结果

补强前：`app/items.py` 95%（11 行未覆盖）、`app/auth.py` 97%（3 行未覆盖）。

| 位置 | 分支含义 | 可达性 | 处理 |
|---|---|---|---|
| `items.py` 42 | `valid_image_url` 收到非字符串 | 可达：`images: [{"url": 123}]` | 新增用例 |
| `items.py` 65 | 给非「正常」状态物品上传图片 → 404 | 可达：先下架再上传 | 新增用例 |
| `items.py` 116 | 发布时分类不存在 → 400 | 可达 | 新增用例 |
| `items.py` 145 | 发布时 `trade_method` 非法 → 400 | 可达 | 新增用例 |
| `items.py` 148 | 发布时 `description` 非字符串 → 400 | 可达 | 新增用例 |
| `items.py` 151 | 发布时 `images` 不是数组 → 400 | 可达 | 新增用例 |
| `items.py` 154 | 发布时单个 `image` 不是对象 → 422 | 可达 | 新增用例 |
| `items.py` 274 | 编辑时未提供任何可更新字段 → 400 | 可达 | 新增用例 |
| `items.py` 296 | 编辑时 `description` 非字符串 → 400 | 可达 | 新增用例 |
| `items.py` 301 | 编辑时 `trade_method` 非法 → 400 | 可达 | 新增用例 |
| `items.py` 212 | `query_items` 的 `per_page is None` 分支 | **当前不可达**：`items.py` 与 `web.py` 两处调用都传入整数 | 不覆盖 |
| `auth.py` 146 | 注册时邮箱重复 → 409 | 可达 | 新增用例 |
| `auth.py` 28 | `verify_password` 收到畸形摘要 → False | 可达（函数级）：调用方直接注入畸形串 | 新增用例 |
| `auth.py` 99 | 令牌有效但用户行已不存在 → 匿名 | **当前不可达**：令牌表对用户有外键约束，正常路径不会悬空 | 不覆盖 |

## 3. 两处不可达分支的处置

1. `items.py` 212 `query_items(per_page=None)`：这是「不分页取全量」的预留能力，目前没有任何调用方使用。
   保留代码但不写测试——为死分支造用例只会增加维护成本；若将来页面线要「一次取全量」，由那次变更连同用例一起加。
   已在此登记为**可清理候选**，不在本 PR 删除，避免与页面线并发改动冲突。
2. `auth.py` 99：命中它需要「`AuthToken` 指向已被删除的用户」，即破坏外键完整性。
   这类测试要直接篡改库表，收益低于对测试套件的污染成本，故不覆盖。

## 4. 新增用例

| 用例 | 覆盖位置 |
|---|---|
| `test_create_item_rejects_invalid_trade_method` | `items.py` 145 |
| `test_create_item_rejects_non_string_description` | `items.py` 148 |
| `test_create_item_rejects_images_not_list` | `items.py` 151 |
| `test_create_item_rejects_non_object_image` | `items.py` 154 |
| `test_create_item_rejects_non_string_image_url` | `items.py` 42 |
| `test_create_item_rejects_unknown_category` | `items.py` 116 |
| `test_upload_image_to_archived_item_returns_404` | `items.py` 65 |
| `test_patch_item_requires_updatable_field` | `items.py` 274 |
| `test_patch_item_rejects_non_string_description` | `items.py` 296 |
| `test_patch_item_rejects_invalid_trade_method` | `items.py` 301 |
| `test_register_duplicate_email` | `auth.py` 146 |
| `test_verify_password_rejects_malformed_hash` | `auth.py` 28 |

覆盖变化：`app/items.py` 95% → **99%**；`app/auth.py` 97% → **99%**；全仓 95% → **97%**。

## 5. 边界

- 仅新增测试与本文档，不改动 `app/`、`templates/`、schema 与页面路由，无合并顺序依赖。
- 未触碰 `app/web.py`、`app/db.py`、`templates/*` 三个热点。

## 6. 验证方式

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m flake8 app tests scripts
.venv/bin/python scripts/smoke_e2e.py
```
