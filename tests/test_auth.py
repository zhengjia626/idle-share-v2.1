def register_user(client, username, password):
    resp = client.post("/api/auth/register", json={
        "username": username,
        "email": username + "@example.com",
        "password": password,
    })
    assert resp.status_code == 201
    body = resp.get_json()
    assert "token" in body
    return body["token"]


def login_user(client, username, password):
    resp = client.post("/api/auth/login", json={
        "username": username,
        "password": password,
    })
    assert resp.status_code == 200
    return resp.get_json()["token"]


def test_register_success(client):
    token = register_user(client, "alice", "secret123")
    assert token


def test_register_duplicate_username(client):
    register_user(client, "alice", "secret123")
    resp = client.post("/api/auth/register", json={
        "username": "alice",
        "email": "other@example.com",
        "password": "secret123",
    })
    assert resp.status_code == 409


def test_login_success(client):
    register_user(client, "alice", "secret123")
    token = login_user(client, "alice", "secret123")
    assert token


def test_login_wrong_password(client):
    register_user(client, "alice", "secret123")
    resp = client.post("/api/auth/login", json={
        "username": "alice", "password": "wrong",
    })
    assert resp.status_code == 401


def test_protected_endpoint_without_token(client):
    resp = client.get("/api/items")
    assert resp.status_code == 401


def test_password_stored_hashed(app, client):
    register_user(client, "alice", "secret123")
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        row = conn.execute(
            "SELECT password FROM User WHERE username = 'alice'"
        ).fetchone()
        assert row is not None
        assert row["password"] != "secret123"
        assert row["password"].startswith("pbkdf2")


def test_register_response_has_no_password(client):
    resp = client.post("/api/auth/register", json={
        "username": "alice",
        "email": "alice@example.com",
        "password": "secret123",
    })
    assert resp.status_code == 201
    body = resp.get_json()
    assert "password" not in body["user"]


def test_login_response_has_no_password(client):
    register_user(client, "alice", "secret123")
    resp = client.post("/api/auth/login", json={
        "username": "alice", "password": "secret123",
    })
    assert resp.status_code == 200
    body = resp.get_json()
    assert "password" not in body["user"]


def test_create_app_twice_with_same_file_db(tmp_path):
    from app import create_app

    db_path = tmp_path / "test.db"
    create_app({"DATABASE": str(db_path), "TESTING": True})
    create_app({"DATABASE": str(db_path), "TESTING": True})


def test_register_duplicate_email(client):
    register_user(client, "alice", "secret123")
    resp = client.post("/api/auth/register", json={
        "username": "bob",
        "email": "alice@example.com",
        "password": "secret123",
    })
    assert resp.status_code == 409


def test_verify_password_rejects_malformed_hash():
    from app.auth import verify_password

    assert verify_password("secret123", "not-a-hash") is False
    assert verify_password("secret123", "pbkdf2$md5$salt$digest") is False
