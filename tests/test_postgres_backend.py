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
        self.closed = False

    def cursor(self):
        return FakeCursor(self.rows, self.log)

    def commit(self):
        pass

    def close(self):
        self.closed = True


def test_pg_proxy_execute_returns_fetch_cursor():
    conn = FakeConnection()
    proxy = db_module.PgDbProxy(conn)
    cursor = proxy.execute("SELECT 1 AS x")
    assert cursor.fetchall() == []


def test_init_db_postgres_with_fake_connection(monkeypatch):
    fake = FakeConnection()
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
        assert not fake.closed
    assert fake.closed
    schema_statements = [
        s for s in fake.log if "CREATE TABLE" in s
    ]
    assert any(
        'CREATE TABLE IF NOT EXISTS "User"' in s
        for s in schema_statements
    )
    alter_statements = [s for s in fake.log if "ALTER TABLE" in s]
    # User 的 display_name/bio、Item 的 region 与四级行政区划列
    assert len(alter_statements) == 7
    for statement in alter_statements:
        assert "ADD COLUMN IF NOT EXISTS" in statement
    joined = "\n".join(alter_statements)
    for column in ("province", "city", "district", "street"):
        assert (
            "ALTER TABLE Item ADD COLUMN IF NOT EXISTS %s VARCHAR(64)"
            % column
        ) in joined
