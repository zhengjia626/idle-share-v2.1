"""PostgreSQL end-to-end smoke: SQLite source -> PostgreSQL target.

Usage: python scripts/pg_e2e_smoke.py <postgres-dsn>

Steps:
1. Build a SQLite source database via the Flask app (register a user).
2. Run scripts/migrate_sqlite_to_postgres.py to move it to PostgreSQL.
3. Verify the migrated data (User row, User profile columns) in PostgreSQL.
4. Boot the app with the PostgreSQL DSN and register another user.

Requires psycopg2 (already in requirements.txt).
"""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_MIGRATE = os.path.join(_REPO_ROOT, "scripts", "migrate_sqlite_to_postgres.py")


def _register(client, username, email):
    resp = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": email,
            "password": "secret",
        },
    )
    assert resp.status_code == 201, resp.get_data(as_text=True)
    return resp


def build_source_db(tmp):
    src = os.path.join(tmp, "source.db")
    app = create_app({
        "DATABASE": src,
        "TESTING": True,
        "UPLOAD_FOLDER": os.path.join(tmp, "uploads"),
    })
    client = app.test_client()
    _register(client, "src_user", "src@example.com")
    return src


def verify_migrated(dsn):
    import psycopg2

    conn = psycopg2.connect(dsn)
    try:
        cur = conn.cursor()
        cur.execute('SELECT COUNT(*) FROM "User"')
        (count,) = cur.fetchone()
        assert count >= 1, count
        cur.execute(
            'SELECT column_name FROM information_schema.columns'
            " WHERE table_name = 'User'"
        )
        columns = {row[0] for row in cur.fetchall()}
        assert {"display_name", "bio"} <= columns, columns
    finally:
        conn.close()


def pg_backend_smoke(dsn, tmp):
    app = create_app({
        "DATABASE": dsn,
        "TESTING": True,
        "UPLOAD_FOLDER": os.path.join(tmp, "uploads"),
    })
    client = app.test_client()
    _register(client, "pg_user", "pg@example.com")
    with app.app_context():
        from app.db import get_db

        row = get_db().execute(
            'SELECT COUNT(*) AS n FROM "User"'
        ).fetchone()
        assert row["n"] >= 2, row


def main(argv):
    if len(argv) != 2:
        sys.stderr.write(
            "usage: pg_e2e_smoke.py <postgres-dsn>\n"
        )
        return 2
    dsn = argv[1]
    tmp = tempfile.mkdtemp(prefix="pg_e2e_")
    src = build_source_db(tmp)
    subprocess.run([sys.executable, _MIGRATE, src, dsn], check=True)
    verify_migrated(dsn)
    pg_backend_smoke(dsn, tmp)
    print("PG E2E PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
