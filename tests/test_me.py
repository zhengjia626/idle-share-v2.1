def register_user(client, username):
    resp = client.post("/api/auth/register", json={
        "username": username,
        "email": username + "@example.com",
        "password": "secret123",
    })
    assert resp.status_code == 201
    return resp.get_json()["token"]


def auth_header(token):
    return {"Authorization": "Bearer " + token}


def add_category(app, name="books"):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "INSERT INTO Category (name) VALUES (?)", (name,)
        )
        conn.commit()


def create_item(client, token):
    resp = client.post("/api/items", json={
        "name": "Desk",
        "category": "books",
        "trade_method": "自提",
        "images": [{"url": "http://example.com/desk.jpg"}],
    }, headers=auth_header(token))
    assert resp.status_code == 201
    return resp.get_json()["id"]


def create_request(client, token, item_id):
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": item_id,
            "request_type": "交换",
            "trade_method": "自提",
        },
        headers=auth_header(token),
    )
    assert resp.status_code == 201
    return resp.get_json()["id"]


def test_get_me_returns_profile_without_password(client):
    token = register_user(client, "alice")
    resp = client.get("/api/me", headers=auth_header(token))
    assert resp.status_code == 200
    body = resp.get_json()
    assert "password" not in body
    assert body["username"] == "alice"
    assert body["display_name"] is None
    assert body["bio"] is None


def test_patch_me_updates_profile(client):
    token = register_user(client, "alice")
    resp = client.patch(
        "/api/me",
        json={"display_name": "Alice", "bio": "hi"},
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["display_name"] == "Alice"
    assert body["bio"] == "hi"
    resp = client.get("/api/me", headers=auth_header(token))
    assert resp.get_json()["display_name"] == "Alice"


def test_get_me_summary_returns_three_sections(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    item_b = create_item(client, token_b)
    create_item(client, token_a)
    request_id = create_request(client, token_a, item_b)
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token_b),
    )
    assert resp.status_code == 200
    resp = client.get("/api/me/summary", headers=auth_header(token_a))
    assert resp.status_code == 200
    body = resp.get_json()
    assert set(body.keys()) == {"items", "requests", "trades"}
    assert len(body["items"]) == 1
    assert len(body["requests"]) == 1
    assert len(body["trades"]) == 1


def test_user_profile_columns_idempotent(tmp_path):
    from app import create_app

    db_path = tmp_path / "test.db"
    create_app({"DATABASE": str(db_path), "TESTING": True})
    app2 = create_app({"DATABASE": str(db_path), "TESTING": True})
    with app2.app_context():
        from app.db import get_db

        conn = get_db()
        cols = [row[1] for row in conn.execute(
            "PRAGMA table_info(User)"
        )]
        assert "display_name" in cols
        assert "bio" in cols


def test_me_page_returns_200(client):
    token = register_user(client, "alice")
    resp = client.get("/me", headers=auth_header(token))
    assert resp.status_code == 200
