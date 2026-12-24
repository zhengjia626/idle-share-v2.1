# ADR: PostgreSQL 后端兼容层修复

> **已冻结**：本方向（PostgreSQL / 多实例 / gunicorn / 数据搬家）不再投入，仅保留现有代码与 CI job 维持可用。项目定位见 CLAUDE.md「当前状态」。

对应 `docs/design/09-postgres-migration-adr.md` 的实施补齐。

## 背景

代码走查曾发现 PostgreSQL 后端按现状无法运行（当时仅做代码层面核实，现有单测使用只记录 SQL 的假连接，无法暴露这些问题）；后续由 CI `postgres-e2e` job 在真实 PostgreSQL 上端到端验证。

已识别的不兼容点：

| # | 问题 | 位置 | 后果 |
| --- | --- | --- | --- |
| 1 | `INTEGER PRIMARY KEY AUTOINCREMENT` 不是 PostgreSQL 语法 | `app/db.py` SCHEMA（9 处）、`_pg_schema()` 未转换 | 建表失败 |
| 2 | 外键 `REFERENCES User(id)` 未加引号 | `app/db.py` SCHEMA | 建表失败（`User` 为保留字） |
| 3 | `PgDbProxy.execute` 将 `?` 占位符 SQL 直接交给 psycopg2（paramstyle 为 pyformat） | `app/db.py` | 所有参数化查询失败 |
| 4 | 业务 SQL 中 `User` 表名未加引号（14 处） | `app/auth.py`、`app/me.py`、`app/reviews.py`、`app/web.py` | 查询失败（保留字） |
| 5 | 依赖 `cursor.lastrowid` 取自增主键（5 处） | `items.py`、`requests.py`、`reviews.py`、`notifications.py`、`web.py` | psycopg2 下不可靠 |
| 6 | 仅捕获 `sqlite3.IntegrityError`；失败后未回滚 | `app/reviews.py`、`app/notifications.py` | PostgreSQL 唯一约束冲突 → 500；事务中止后连接不可用 |
| 7 | 迁移脚本对 psycopg2 连接调用 `.execute()`（连接无此方法）；未重置自增序列；表清单缺 `AuthToken` | `scripts/migrate_sqlite_to_postgres.py` | 搬家失败；搬家后新插入与既有 id 冲突 |

## 决策

- **D-PG-1：建表语句转换集中在 `_pg_schema()`**：`INTEGER PRIMARY KEY AUTOINCREMENT` → `SERIAL PRIMARY KEY`；`CREATE TABLE IF NOT EXISTS User` 与 `REFERENCES User(id)` 加双引号。SQLite 路径不变。
- **D-PG-2：业务 SQL 统一写 `"User"`**（双引号标识符，SQLite 与 PostgreSQL 均支持）。
- **D-PG-3：`PgDbProxy.execute` 做占位符转换**：先 `%` → `%%`（psycopg2 在带参数时会解析 `%`），再 `?` → `%s`。约束：应用 SQL 中不得出现字面量 `?` 或 `%`（当前满足）。
- **D-PG-4：自增主键统一走 `insert_returning_id(conn, sql, params)`**：PostgreSQL 追加 `RETURNING id` 并取值，SQLite 用 `lastrowid`。
- **D-PG-5：约束冲突统一捕获 `sqlite3.IntegrityError` 与 `psycopg2.IntegrityError`**，并在失败后 `rollback()`。
- **D-PG-6：迁移脚本改用游标**，表清单补 `AuthToken`，数据复制后对每张表重置 id 序列（`setval(pg_get_serial_sequence(...), MAX(id))`）。

## 备选方案

| 决策项 | 备选 | 决策与理由 |
| --- | --- | --- |
| 表名 | PostgreSQL 中改名为 `app_user` | 需两套 SQL 或视图映射，复杂；双引号标识符是标准 SQL，两端通用 |
| 占位符 | 全部业务 SQL 改写为 `%s` | SQLite 不支持；代理层转换改动面最小 |
| 主键取值 | 业务 SQL 统一写 `RETURNING id` | 依赖 SQLite ≥3.35；用适配函数更稳妥 |

## 验证

- 单元测试（假连接断言 SQL 形态）：占位符转换、`%` 转义、`_pg_schema()` 转换、`insert_returning_id` 两端行为、完整性异常元组、迁移脚本游标与序列重置。
- 守卫测试：扫描 `app/*.py`，禁止出现未加引号的 `User` 表引用；迁移脚本表清单覆盖 SCHEMA 全部表。
- 回归：SQLite 全量测试与冒烟保持全绿（240 passed，flake8 无报错）。
- 真实 PostgreSQL 端到端验证：CI `postgres-e2e` job 使用 `postgres:16` 执行 `scripts/pg_e2e_smoke.py`，覆盖数据搬家与 PG 后端冒烟（本机未单独起 PG 实跑，以 CI 结果为准）。

## 已知差异（PostgreSQL vs SQLite）

- `TIMESTAMP` 列在 PostgreSQL 下由驱动返回 `datetime`，JSON 序列化为 RFC 822 字符串；SQLite 下为 `'YYYY-MM-DD HH:MM:SS'` 字符串。
- 连接在请求结束时由 `teardown_appcontext` 显式关闭（`:memory:` 测试库共享连接除外）。

## 影响

- SQLite 路径行为不变。
- PostgreSQL 路径由"不可用"变为"按设计可用（CI `postgres-e2e` job 覆盖端到端冒烟）"。
