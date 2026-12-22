"""Migrate a SQLite database to PostgreSQL.

Usage: python scripts/migrate_sqlite_to_postgres.py <source.db> <postgres-dsn>

The target PostgreSQL database must already exist. The schema is created
via app.db.init_db (including the User display_name/bio columns);
data is copied table by table in primary key order (rowid order for
SQLite).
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
]


def table_columns(conn, table):
    return [
        row[1] for row in conn.execute(
            'PRAGMA table_info("%s")' % table
        ).fetchall()
    ]


def create_schema(connection):
    init_db(PgDbProxy(connection))


def migrate_table(source, target, table, columns):
    rows = source.execute(
        'SELECT * FROM "%s"' % table
    ).fetchall()
    if not rows:
        return
    col_list = ",".join('"%s"' % col for col in columns)
    placeholders = ",".join(["%s"] * len(columns))
    sql = 'INSERT INTO "%s" (%s) VALUES (%s)' % (
        table, col_list, placeholders
    )
    for row in rows:
        target.execute(sql, list(row))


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
        for table in TABLES:
            columns = table_columns(source, table)
            if columns:
                migrate_table(source, target, table, columns)
        target.commit()
    finally:
        target.close()
        source.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
