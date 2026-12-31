"""Migrate a SQLite database to PostgreSQL.

Usage: python scripts/migrate_sqlite_to_postgres.py <source.db> <postgres-dsn>

The target PostgreSQL database must already exist. The schema is created
via app.db.init_db (including the User display_name/bio columns);
data is copied table by table in primary key order (rowid order for
SQLite), then every id sequence is advanced past the copied rows.
"""
import sys

import sqlite3
import psycopg2
from psycopg2.extras import DictCursor

sys.path.insert(0, __file__.rsplit("/", 1)[0] + "/..")

from app.db import init_db, PgDbProxy  # noqa: E402


TABLES = [
    "User",
    "Category",
    "Item",
    "ItemImage",
    "ExchangeRequest",
    "Trade",
    "Notification",
    "Review",
    "AuthToken",
    "Message",
]


def pg_table_name(table):
    """Name of the table as stored by PostgreSQL.

    ``User`` is created quoted (it is a reserved word); every other
    table is created unquoted and therefore folded to lowercase.
    """
    return '"User"' if table == "User" else table.lower()


def table_columns(conn, table):
    return [
        row[1] for row in conn.execute(
            'PRAGMA table_info("%s")' % table
        ).fetchall()
    ]


def create_schema(connection):
    init_db(PgDbProxy(connection))


def clear_seeded_categories(target_cursor):
    """Remove rows seeded by init_db before copying source categories.

    init_db inserts the default '其他' category into a fresh PostgreSQL
    schema. Copying source Category rows with their original ids would
    collide with that seeded row, so clear it first.
    """
    target_cursor.execute("DELETE FROM category")


def migrate_table(source, target_cursor, table, columns):
    rows = source.execute(
        'SELECT * FROM "%s"' % table
    ).fetchall()
    if not rows:
        return
    col_list = ",".join('"%s"' % col for col in columns)
    placeholders = ",".join(["%s"] * len(columns))
    sql = "INSERT INTO %s (%s) VALUES (%s)" % (
        pg_table_name(table), col_list, placeholders
    )
    for row in rows:
        target_cursor.execute(sql, list(row))


def reset_sequence(target_cursor, table):
    """Advance the id sequence past copied rows (next insert gets a
    free id; an empty table keeps its sequence at the start)."""
    name = pg_table_name(table)
    target_cursor.execute(
        "SELECT setval(pg_get_serial_sequence('%s', 'id'),"
        " COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) FROM %s"
        % (name, name)
    )


def main(argv):
    if len(argv) != 3:
        sys.stderr.write(
            "usage: migrate_sqlite_to_postgres.py"
            " <source.db> <postgres-dsn>\n"
        )
        return 2
    source_path, dsn = argv[1], argv[2]
    source = sqlite3.connect(source_path)
    source.row_factory = sqlite3.Row
    target = psycopg2.connect(dsn, cursor_factory=DictCursor)
    try:
        create_schema(target)
        cursor = target.cursor()
        clear_seeded_categories(cursor)
        for table in TABLES:
            columns = table_columns(source, table)
            if columns:
                migrate_table(source, cursor, table, columns)
        for table in TABLES:
            reset_sequence(cursor, table)
        target.commit()
    finally:
        target.close()
        source.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
