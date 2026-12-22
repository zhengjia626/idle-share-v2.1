import app.db as db_module
from app import create_app


class FakeCursor:
    def __init__(self, rows=None, log=None):
        self._rows = list(rows or [])
        self._pos = 0
        self.log = log if log is not None else []

    def execute(self, sql, params=()):
        self.log.append(sql)

    def fetchone(self):
        if self._pos < len(self._rows):
            row = dict(self._rows[self._pos])
            self._pos += 1
            return row
        return None

    def fetchall(self):
        rows = self._rows[self._pos:]
        self._pos = len(self._rows)
        return rows

    def close(self):
        pass


class FakeConnection:
    def __init__(self, rows=None):
        self.rows = list(rows or [])
        self.log = []

    def cursor(self):
        return FakeCursor(self.rows, self.log)

    def commit(self):
        pass


USER_COLUMNS = [
    {"column_name": "id"},
    {"column_name": "username"},
    {"column_name": "email"},
    {"column_name": "password"},
    {"column_name": "created_at"},
]


def test_pg_proxy_execute_returns_fetch_cursor():
    conn = FakeConnection()
    proxy = db_module.PgDbProxy(conn)
    cursor = proxy.execute("SELECT 1 AS x")
    assert cursor.fetchall() == []


def test_init_db_postgres_with_fake_connection(monkeypatch):
    fake = FakeConnection(rows=USER_COLUMNS)
    monkeypatch.setattr(
        "psycopg2.connect", lambda *args, **kwargs: fake
    )
    app = create_app({
        "DATABASE": "postgresql://u:p@localhost/testdb",
        "TESTING": True,
        "UPLOAD_FOLDER": "/tmp/test_uploads",
    })
    with app.app_context():
        from app.db import get_db

        assert isinstance(get_db(), db_module.PgDbProxy)
    schema_statements = [
        s for s in fake.log if "CREATE TABLE" in s
    ]
    assert any(
        'CREATE TABLE IF NOT EXISTS "User"' in s
        for s in schema_statements
    )
    info_queries = [s for s in fake.log if "information_schema" in s]
    assert info_queries
    alter_statements = [s for s in fake.log if "ALTER TABLE" in s]
    assert len(alter_statements) == 2
