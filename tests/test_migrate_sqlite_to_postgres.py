import importlib.util
import sqlite3
from pathlib import Path

import app.db as db_module

_here = Path(__file__).parent
_spec = importlib.util.spec_from_file_location(
    "mig", _here.parent / "scripts" / "migrate_sqlite_to_postgres.py"
)
mig = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mig)


class FakeSource:
    def __init__(self, rows):
        self._rows = rows

    def execute(self, sql):
        rows = self._rows

        class C:
            def fetchall(self):
                return rows

        return C()


class FakeCursor:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))


def test_table_columns_matches_schema():
    conn = sqlite3.connect(":memory:")
    schema = db_module.SCHEMA
    conn.executescript(schema)
    cols = mig.table_columns(conn, "Item")
    assert cols == [
        "id", "seller_id", "category_id", "name", "description",
        "trade_method", "region", "province", "city", "district",
        "street", "status", "created_at",
    ]


def test_clear_seeded_categories_deletes_init_db_seed():
    cursor = FakeCursor()
    mig.clear_seeded_categories(cursor)
    assert cursor.calls == [("DELETE FROM category", ())]


def test_migrate_table_builds_insert_with_row_values():
    cursor = FakeCursor()
    row = [1, 1, 1, "相机", None, None, None, None]
    mig.migrate_table(FakeSource([row]), cursor, "Item", list(row))
    assert len(cursor.calls) == 1
    sql, params = cursor.calls[0]
    assert "INSERT INTO item" in sql
    assert params == row


def test_migrate_table_quotes_user_table():
    cursor = FakeCursor()
    row = [1, "alice", "alice@example.com", "hash", None]
    mig.migrate_table(FakeSource([row]), cursor, "User", list(row))
    sql, _ = cursor.calls[0]
    assert 'INSERT INTO "User"' in sql


def test_reset_sequence_uses_stored_table_name():
    cursor = FakeCursor()
    mig.reset_sequence(cursor, "User")
    sql, _ = cursor.calls[0]
    assert "pg_get_serial_sequence('\"User\"', 'id')" in sql
    assert 'FROM "User"' in sql
    mig.reset_sequence(cursor, "Item")
    sql, _ = cursor.calls[1]
    assert "pg_get_serial_sequence('item', 'id')" in sql
    assert "FROM item" in sql


def test_table_list_covers_every_schema_table():
    conn = sqlite3.connect(":memory:")
    conn.executescript(db_module.SCHEMA)
    names = {
        row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master"
            " WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    assert names <= set(mig.TABLES)


def test_pg_schema_quotes_user_table():
    schema = db_module._pg_schema()
    assert 'CREATE TABLE IF NOT EXISTS "User"' in schema
    statements = [s for s in schema.split(";") if s.strip()]
    assert statements
    for statement in statements:
        assert 'CREATE TABLE IF NOT EXISTS "User"' in statement or (
            'CREATE TABLE IF NOT EXISTS' in statement
        )


class _FakeCursor:
    def __init__(self, log):
        self.log = log

    def execute(self, sql, params=()):
        self.log.append(sql)

    def fetchall(self):
        return []

    def close(self):
        pass


class _FakeConnection:
    def __init__(self):
        self.log = []

    def cursor(self):
        return _FakeCursor(self.log)

    def commit(self):
        pass


def test_create_schema_adds_user_profile_columns():
    conn = _FakeConnection()
    mig.create_schema(conn)
    sql = "\n".join(conn.log)
    assert 'CREATE TABLE IF NOT EXISTS "User"' in sql
    assert (
        'ALTER TABLE "User" ADD COLUMN IF NOT EXISTS'
        " display_name VARCHAR(64)" in sql
    )
    assert (
        'ALTER TABLE "User" ADD COLUMN IF NOT EXISTS bio VARCHAR(255)'
        in sql
    )
