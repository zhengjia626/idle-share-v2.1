import sqlite3

import pytest

from app import create_app


def test_connection_is_closed_when_context_ends(tmp_path):
    app = create_app({
        "DATABASE": str(tmp_path / "life.db"), "TESTING": True,
    })
    with app.app_context():
        from app.db import close_db, get_db

        conn = get_db()
        close_db()
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")


def test_memory_connection_is_kept_open():
    app = create_app({"DATABASE": ":memory:", "TESTING": True})
    with app.app_context():
        from app.db import close_db, get_db

        conn = get_db()
        close_db()
        assert conn.execute("SELECT 1").fetchone()[0] == 1


def test_requests_reopen_the_connection(app, client):
    assert client.get("/").status_code == 200
    assert client.get("/").status_code == 200
    with app.app_context():
        from app.db import get_db

        assert get_db().execute("SELECT COUNT(*) FROM User").fetchone()[0] >= 0
