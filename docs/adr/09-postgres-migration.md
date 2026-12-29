# ADR: 多实例部署演进 —— SQLite 迁移 PostgreSQL

> **已冻结**：本方向（PostgreSQL / 多实例 / gunicorn / 数据搬家）不再投入，仅保留现有代码与 CI job 维持可用。项目定位见 CLAUDE.md「当前状态」。

## 背景

当前架构（技术栈 ADR D2）使用 SQLite 文件存储，天然受单实例/单写者限制：
- 同一 SQLite 文件被多个进程/实例同时打开时，写冲突与锁竞争会失败；
- 多实例部署（多台机器/容器）无法共享同一份数据；
- 并发写入场景（如请求/交易状态流转）需要更强的隔离。

需求演进方向（CLAUDE.md「下一步」）明确包含多实例部署演进。

## 决策

- **D-PG：数据存储迁移至 PostgreSQL**（保留 Flask + Jinja2 技术栈不变）。
- 迁移分阶段：
  1. 新增可选 PostgreSQL 后端（`IDLE_SHARE_DB` 环境变量可指向 PostgreSQL DSN），
     代码层不感知存储后端（统一走 SQL 接口）。
  2. 在 SQLite 与 PostgreSQL 之间做一次数据搬家（schema 兼容）。
- 存量 SQLite 数据库通过迁移脚本（`scripts/migrate_sqlite_to_postgres.py`）导出。

## 迁移要点（设计记录，实现后续）

- schema：现有 DDL（`app/db.py` SCHEMA）基本兼容 PostgreSQL；
  - `executescript` 语义差异：PostgreSQL 需使用 `executescript` 等价或 `executes` 循环；
  - `PRAGMA table_info`（`_ensure_user_profile_columns`）需替换为
    information_schema 查询。
- 约束：Review.rating CHECK 1–5 在 PostgreSQL 用 `CHECK (rating BETWEEN 1 AND 5)`（DDL 已兼容）；
  UNIQUE(trade_id, reviewer_id) 同样兼容。
- 代码层：当前全量使用标准 SQL（`conn.execute` + 参数绑定），
  迁移时无需改动业务逻辑；仅 db 层连接与 schema 初始化需要适配。

## 实施进展（设计阶段已定，连接层代码已就位）

- `app/db.py` 已支持 `IDLE_SHARE_DB` 为 `postgres://`/`postgresql://` DSN：
  - `get_db()` 用 psycopg2（`cursor_factory=DictCursor`）连接，并以 `PgDbProxy`
    适配为应用代码使用的 `conn.execute()/executescript()/commit()` API；
  - `init_db` 对 PG 走 `_init_db_postgres`：schema 经 `_pg_schema()` 处理
    （`"User"` 表名加引号）；缺失的 `display_name`/`bio` 列通过
    information_schema 检查后 ALTER 添加。
- `requirements.txt` 已加入 `psycopg2-binary==2.9.12`。
- 数据搬家脚本 `scripts/migrate_sqlite_to_postgres.py` 已落盘（用法：
  `python scripts/migrate_sqlite_to_postgres.py <source.db> <postgres-dsn>`；
  目标库需已存在）。
- `create_schema` 改为复用 `app.db.init_db`（经 `PgDbProxy` 适配），
  目标 schema 会为 `"User"` 补充 `display_name`/`bio` 列
  （信息_schema 检查后 ALTER），否则搬家时复制源 `User` 的
  `display_name`/`bio` 列会因目标表缺列而失败。
- 真实 PG 环境的验证：CI 已添加 PostgreSQL service（postgres:16），
  可用 DSN `postgresql://postgres:postgres@localhost:5432/idle_share_test`
  跑数据搬家脚本与 PG 后端冒烟。
- CI 已新增 `postgres-e2e` job：通过 `scripts/pg_e2e_smoke.py` 走完整链路
  （生成 SQLite 源库 → 运行搬家脚本 → 校验 PostgreSQL 中数据与列 →
  以 PG DSN 启动应用并注册用户）。
- 兼容层修复（建表语法、占位符、`"User"` 引用、自增主键、迁移脚本游标与
  序列重置）见 `docs/adr/13-postgres-compat.md`；真实 PostgreSQL 端到端验证由上述
  `postgres-e2e` job 覆盖（本机未单独起 PG 实跑，以 CI 结果为准）。

## 备选方案

| 备选 | 决策与理由 |
| --- | --- |
| 保持 SQLite 并用外部共享存储（如 LiteFS/Redis） | 单实例语义复杂，事务隔离差，不推荐 |
| MySQL | 功能对齐度一般，生态不如 PostgreSQL 主流 |
| 保持 SQLite 仅单进程 | 满足 MVP；多实例部署暂不支持 |

## 后果

- 新增 PostgreSQL 驱动依赖（如 psycopg2-binary / pg8000）；
- CI 已通过 `services:` 添加 postgres:16 并运行 `postgres-e2e` job（见 `.github/workflows/ci.yml`）。
- 现有 SQLite 测试路径保持不变（向后兼容，默认仍为 SQLite）。
