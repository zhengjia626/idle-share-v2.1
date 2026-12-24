import hashlib
import time

from app import create_app


def register_api(client, username="alice", password="secret123"):
    resp = client.post("/api/auth/register", json={
        "username": username,
        "email": username + "@example.com",
        "password": password,
    })
    assert resp.status_code == 201
    return resp.get_json()["token"]


def auth_header(token):
    return {"Authorization": "Bearer " + token}


def test_token_survives_app_restart(tmp_path):
    db_path = str(tmp_path / "restart.db")
    token = register_api(create_app({
        "DATABASE": db_path, "TESTING": True,
    }).test_client())
    restarted = create_app({
        "DATABASE": db_path, "TESTING": True,
    }).test_client()
    resp = restarted.get("/api/items", headers=auth_header(token))
    assert resp.status_code == 200


def test_expired_token_is_rejected(app, client):
    token = register_api(client)
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "UPDATE AuthToken SET expires_at = ?", (int(time.time()) - 1,)
        )
        conn.commit()
    resp = client.get("/api/items", headers=auth_header(token))
    assert resp.status_code == 401


def test_logout_revokes_token(client):
    token = register_api(client)
    resp = client.post("/api/auth/logout", headers=auth_header(token))
    assert resp.status_code == 200
    assert resp.get_json() == {"logged_out": True}
    resp = client.get("/api/items", headers=auth_header(token))
    assert resp.status_code == 401


def test_logout_without_token_returns_401(client):
    resp = client.post("/api/auth/logout")
    assert resp.status_code == 401


def test_logout_with_invalid_token_returns_401(client):
    resp = client.post("/api/auth/logout", headers=auth_header("nope"))
    assert resp.status_code == 401


def test_token_stored_as_sha256_digest(app, client):
    token = register_api(client)
    with app.app_context():
        from app.db import get_db

        rows = get_db().execute(
            "SELECT token_hash FROM AuthToken"
        ).fetchall()
    assert len(rows) == 1
    stored = rows[0]["token_hash"]
    assert stored != token
    assert len(stored) == 64
    assert stored == hashlib.sha256(token.encode("utf-8")).hexdigest()


def test_web_login_sets_httponly_cookie_and_keeps_identity(client):
    register_api(client)
    resp = client.post(
        "/login", data={"username": "alice", "password": "secret123"}
    )
    assert resp.status_code == 302
    cookie = resp.headers["Set-Cookie"]
    assert "idle_share_token=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie
    me = client.get("/me")
    assert me.status_code == 200
    assert "用户名：alice" in me.data.decode()


def test_web_me_without_session_redirects_to_login(client):
    me = client.get("/me")
    assert me.status_code == 302
    assert me.headers["Location"] == "/login"


def test_invalid_cookie_redirects_to_login(client):
    client.set_cookie("idle_share_token", "bogus")
    me = client.get("/me")
    assert me.status_code == 302
    assert me.headers["Location"] == "/login"


def test_web_register_logs_in_and_logout_requires_login_again(client):
    resp = client.post("/register", data={
        "username": "bob",
        "email": "bob@example.com",
        "password": "secret123",
    })
    assert resp.status_code == 302
    assert "用户名：bob" in client.get("/me").data.decode()
    resp = client.post("/logout")
    assert resp.status_code == 302
    me = client.get("/me")
    assert me.status_code == 302
    assert me.headers["Location"] == "/login"


def test_page_ignores_bearer_header(client):
    token = register_api(client)
    resp = client.get("/me", headers=auth_header(token))
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"


def test_api_ignores_cookie(client):
    register_api(client)
    client.post(
        "/login", data={"username": "alice", "password": "secret123"}
    )
    resp = client.get("/api/items")
    assert resp.status_code == 401


def test_login_failure_renders_html_error(client):
    register_api(client)
    resp = client.post(
        "/login", data={"username": "alice", "password": "wrong"}
    )
    assert resp.status_code == 401
    assert resp.headers["Content-Type"].startswith("text/html")
    assert "Invalid username or password" in resp.data.decode()


def test_issuing_token_purges_expired_tokens(app, client):
    old_token = register_api(client, "alice")
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "UPDATE AuthToken SET expires_at = ?", (int(time.time()) - 1,)
        )
        conn.commit()
    register_api(client, "bob")
    with app.app_context():
        from app.db import get_db

        rows = get_db().execute(
            "SELECT token_hash FROM AuthToken"
        ).fetchall()
    assert len(rows) == 1
    resp = client.get("/api/items", headers=auth_header(old_token))
    assert resp.status_code == 401


def test_nav_shows_username_and_logout_when_logged_in(client):
    register_api(client)
    client.post(
        "/login", data={"username": "alice", "password": "secret123"}
    )
    body = client.get("/").data.decode()
    assert 'action="/logout"' in body
    assert "退出" in body
    assert 'href="/login"' not in body


def test_nav_shows_login_links_when_anonymous(client):
    body = client.get("/").data.decode()
    assert 'href="/login"' in body
    assert 'href="/register"' in body
