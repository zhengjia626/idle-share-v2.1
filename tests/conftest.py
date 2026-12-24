import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    db_path = tmp_path / "test.db"
    app = create_app({
        "DATABASE": str(db_path),
        "TESTING": True,
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
    })
    yield app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def web_login(client):
    """Log a registered user into the page session (Cookie).

    Pages only accept the session Cookie; API tests keep using the
    Bearer header.  Calling it again switches the logged-in user.
    """
    def login(username, password="secret123"):
        resp = client.post(
            "/login",
            data={"username": username, "password": password},
        )
        assert resp.status_code == 302
        return resp
    return login
