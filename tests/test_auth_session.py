import hashlib
import os
import time

import pytest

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


PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"pngdata"


def _add_category(app, name="books"):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute("INSERT INTO Category (name) VALUES (?)", (name,))
        conn.commit()


def _counts(app):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        return tuple(
            conn.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
            for t in ("Item", "ExchangeRequest", "Notification", "Trade")
        )


@pytest.mark.parametrize("path", [
    "/items/new",
    "/items/999/edit",
    "/items/999/archive",
    "/items/999/delete",
    "/items/999/images",
    "/items/999/request",
    "/requests/999/respond",
    "/requests/999/cancel",
    "/requests/999/messages",
    "/trades/999/complete",
    "/trades/999/cancel",
    "/trades/999/review",
    "/notifications/999/read",
    "/notifications/999/reply",
    "/me",
])
def test_anonymous_page_write_redirects_to_login_without_mutation(
    app, client, path
):
    register_api(client)
    _add_category(app)
    before = _counts(app)
    resp = client.post(path)
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"
    assert _counts(app) == before


def test_anonymous_personal_pages_redirect_and_public_pages_render(
    app, client
):
    token = register_api(client)
    _add_category(app)
    resp = client.post(
        "/api/items",
        json={
            "name": "Desk",
            "category": "books",
            "trade_method": "自提",
            "images": [],
            "province": "浙江省",
            "city": "杭州市",
            "district": "西湖区",
            "street": "文新街道",
        },
        headers=auth_header(token),
    )
    assert resp.status_code == 201
    item_id = resp.get_json()["id"]
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    fname = "sample.png"
    with open(
        os.path.join(app.config["UPLOAD_FOLDER"], fname), "wb"
    ) as f:
        f.write(PNG_BYTES)
    for path in ("/me", "/items/mine", "/requests", "/trades",
                 "/notifications"):
        page = client.get(path)
        assert page.status_code == 302
        assert page.headers["Location"] == "/login"
    for path in ("/", "/items/%d" % item_id, "/uploads/" + fname,
                 "/login", "/register"):
        page = client.get(path)
        assert page.status_code == 200


def test_expired_cookie_redirects_to_login(app, client):
    register_api(client)
    login = client.post(
        "/login", data={"username": "alice", "password": "secret123"}
    )
    assert login.status_code == 302
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "UPDATE AuthToken SET expires_at = ?", (int(time.time()) - 1,)
        )
        conn.commit()
    resp = client.get("/me")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"


def test_trade_detail_non_participant_returns_403_html(
    app, client, web_login
):
    owner = register_api(client, "alice")
    requester = register_api(client, "bob")
    _add_category(app)
    item = client.post(
        "/api/items",
        json={
            "name": "Desk",
            "category": "books",
            "trade_method": "自提",
            "images": [],
            "province": "浙江省",
            "city": "杭州市",
            "district": "西湖区",
            "street": "文新街道",
        },
        headers=auth_header(owner),
    ).get_json()
    req = client.post(
        "/api/requests",
        json={
            "target_item_id": item["id"], "request_type": "成交",
            "trade_method": "自提",
        },
        headers=auth_header(requester),
    ).get_json()
    resp = client.post(
        "/api/requests/%d/respond" % req["id"],
        json={"respond": "accept"},
        headers=auth_header(owner),
    )
    assert resp.status_code == 200
    trades = client.get(
        "/api/trades", headers=auth_header(owner)
    ).get_json()
    trade_id = trades["data"][0]["id"]
    register_api(client, "outsider")
    web_login("outsider")
    page = client.get("/trades/%d" % trade_id)
    assert page.status_code == 403
    assert page.headers["Content-Type"].startswith("text/html")
    assert 'href="/"' in page.get_data(as_text=True)


def test_page_create_item_missing_name_returns_400_html_matching_api(
    app, client, web_login
):
    token = register_api(client)
    _add_category(app)
    web_login("alice")
    page = client.post(
        "/items/new",
        data={"category": "books", "trade_method": "自提"},
    )
    assert page.status_code == 400
    assert page.headers["Content-Type"].startswith("text/html")
    assert 'href="/"' in page.get_data(as_text=True)
    api = client.post(
        "/api/items",
        json={"category": "books", "trade_method": "自提"},
        headers=auth_header(token),
    )
    assert api.status_code == 400
    assert page.status_code == api.status_code
