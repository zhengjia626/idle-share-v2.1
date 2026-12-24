import re
import sqlite3
from pathlib import Path

import psycopg2

import app.db as db_module


class RecordingCursor:
    def __init__(self, rows=None):
        self.rows = list(rows or [])
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((sql, params))

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None

    def close(self):
        pass


class RecordingConnection:
    def __init__(self, rows=None):
        self._cursor = RecordingCursor(rows)
        self.rolled_back = 0

    def cursor(self):
        return self._cursor

    def commit(self):
        pass

    def rollback(self):
        self.rolled_back += 1


def test_execute_converts_placeholders_to_pyformat():
    conn = RecordingConnection()
    db_module.PgDbProxy(conn).execute(
        "SELECT * FROM Item WHERE id = ? AND status = ?",
        (1, "正常"),
    )
    sql, params = conn._cursor.calls[0]
    assert sql == "SELECT * FROM Item WHERE id = %s AND status = %s"
    assert params == (1, "正常")


def test_execute_escapes_literal_percent():
    conn = RecordingConnection()
    db_module.PgDbProxy(conn).execute(
        "SELECT * FROM Item WHERE name LIKE '%desk%' AND id = ?", (1,)
    )
    sql, _ = conn._cursor.calls[0]
    assert sql == (
        "SELECT * FROM Item WHERE name LIKE '%%desk%%' AND id = %s"
    )


def test_pg_schema_converts_autoincrement_and_user_references():
    schema = db_module._pg_schema()
    assert "AUTOINCREMENT" not in schema
    assert schema.count("SERIAL PRIMARY KEY") == 10
    assert "REFERENCES User(id)" not in schema
    assert schema.count('REFERENCES "User"(id)') == 8
    assert 'CREATE TABLE IF NOT EXISTS "User"' in schema


def test_insert_returning_id_appends_returning_on_postgres():
    conn = RecordingConnection(rows=[{"id": 7}])
    new_id = db_module.insert_returning_id(
        db_module.PgDbProxy(conn),
        "INSERT INTO Item (name) VALUES (?)",
        ("Desk",),
    )
    assert new_id == 7
    sql, params = conn._cursor.calls[0]
    assert sql == "INSERT INTO Item (name) VALUES (%s) RETURNING id"
    assert params == ("Desk",)


def test_insert_returning_id_uses_lastrowid_on_sqlite():
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE Item (id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " name TEXT)"
    )
    new_id = db_module.insert_returning_id(
        conn, "INSERT INTO Item (name) VALUES (?)", ("Desk",)
    )
    assert new_id == 1
    row = conn.execute(
        "SELECT name FROM Item WHERE id = ?", (new_id,)
    ).fetchone()
    assert row[0] == "Desk"


def test_rollback_is_forwarded_to_connection():
    conn = RecordingConnection()
    db_module.PgDbProxy(conn).rollback()
    assert conn.rolled_back == 1


def test_integrity_error_types_cover_both_drivers():
    errors = db_module.integrity_error_types()
    assert sqlite3.IntegrityError in errors
    assert psycopg2.IntegrityError in errors


def test_app_sql_never_references_unquoted_user_table():
    pattern = re.compile(r"\b(?:FROM|INTO|UPDATE|JOIN)\s+User\b")
    offenders = []
    app_dir = Path(__file__).parent.parent / "app"
    for path in sorted(app_dir.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                offenders.append("%s:%d" % (path.name, number))
    assert offenders == []


def test_normalize_item_image_urls_is_postgres_safe():
    conn = RecordingConnection()
    db_module._normalize_item_image_urls(db_module.PgDbProxy(conn))
    sql, params = conn._cursor.calls[0]
    assert sql == (
        "UPDATE ItemImage SET url = '/' || url"
        " WHERE url LIKE 'uploads/%%'"
    )
    assert params == ()
