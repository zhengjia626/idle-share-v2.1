import sqlite3

import pytest

import app.db as db_module


class RaisingConnection:
    def __init__(self, error):
        self.error = error
        self.statements = []

    def execute(self, sql):
        self.statements.append(sql)
        raise self.error


def test_add_column_tolerates_duplicate_column():
    conn = RaisingConnection(
        sqlite3.OperationalError("duplicate column name: display_name")
    )
    db_module._add_column(conn, "User", "display_name VARCHAR(64)")
    assert conn.statements == [
        "ALTER TABLE User ADD COLUMN display_name VARCHAR(64)"
    ]


def test_add_column_reraises_other_errors():
    conn = RaisingConnection(sqlite3.OperationalError("database is locked"))
    with pytest.raises(sqlite3.OperationalError):
        db_module._add_column(conn, "User", "bio VARCHAR(255)")


def test_ensure_user_profile_columns_is_idempotent():
    conn = sqlite3.connect(":memory:")
    conn.executescript(db_module.SCHEMA)
    db_module._ensure_user_profile_columns(conn)
    db_module._ensure_user_profile_columns(conn)
    names = {
        row[1] for row in conn.execute("PRAGMA table_info(User)")
    }
    assert {"display_name", "bio"} <= names


def test_schema_initializes_user_table():
    conn = sqlite3.connect(":memory:")
    conn.executescript(db_module.SCHEMA)
    user_count = conn.execute("SELECT COUNT(*) FROM User").fetchone()[0]
    assert user_count == 1


def test_schema_initializes_category_and_item_tables():
    conn = sqlite3.connect(":memory:")
    conn.executescript(db_module.SCHEMA)
    cat_count = conn.execute("SELECT COUNT(*) FROM Category").fetchone()[0]
    item_count = conn.execute("SELECT COUNT(*) FROM Item").fetchone()[0]
    assert cat_count == 1
    assert item_count == 1


def test_schema_initializes_user_table():
    conn = sqlite3.connect(":memory:")
    conn.executescript(db_module.SCHEMA)
    user_count = conn.execute("SELECT COUNT(*) FROM User").fetchone()[0]
    assert user_count == 1


def test_schema_initializes_category_and_item_tables():
    conn = sqlite3.connect(":memory:")
    conn.executescript(db_module.SCHEMA)
    cat_count = conn.execute("SELECT COUNT(*) FROM Category").fetchone()[0]
    item_count = conn.execute("SELECT COUNT(*) FROM Item").fetchone()[0]
    assert cat_count == 1
    assert item_count == 1
