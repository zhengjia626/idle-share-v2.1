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
        "province": "浙江省",
        "city": "杭州市",
        "district": "西湖区",
        "street": "文新街道",
    }, headers=auth_header(token))
    assert resp.status_code == 201
    return resp.get_json()["id"]


def create_request(client, token, item_id):
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": item_id,
            "request_type": "成交",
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


def test_me_page_returns_200(client, web_login):
    register_user(client, "alice")
    web_login("alice")
    resp = client.get("/me")
    assert resp.status_code == 200


def test_patch_me_display_name_too_long(client):
    token = register_user(client, "alice")
    resp = client.patch(
        "/api/me",
        json={"display_name": "x" * 65},
        headers=auth_header(token),
    )
    assert resp.status_code == 422


def test_patch_me_bio_too_long(client):
    token = register_user(client, "alice")
    resp = client.patch(
        "/api/me",
        json={"bio": "y" * 256},
        headers=auth_header(token),
    )
    assert resp.status_code == 422


def test_patch_me_display_name_invalid_type(client):
    token = register_user(client, "alice")
    resp = client.patch(
        "/api/me",
        json={"display_name": 123},
        headers=auth_header(token),
    )
    assert resp.status_code == 422


def test_patch_me_bio_invalid_type(client):
    token = register_user(client, "alice")
    resp = client.patch(
        "/api/me",
        json={"bio": True},
        headers=auth_header(token),
    )
    assert resp.status_code == 422


def test_summary_matches_list_interfaces(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    create_item(client, token_a)
    item_b = create_item(client, token_b)
    request_id = create_request(client, token_a, item_b)
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token_b),
    )
    assert resp.status_code == 200
    resp = client.get("/api/me/summary", headers=auth_header(token_a))
    summary = resp.get_json()
    resp = client.get("/api/me", headers=auth_header(token_a))
    alice_id = resp.get_json()["id"]
    resp = client.get("/api/items", headers=auth_header(token_a))
    items = resp.get_json()["data"]
    assert summary["items"] == [
        i for i in items if i["seller_id"] == alice_id
    ]
    resp = client.get("/api/requests", headers=auth_header(token_a))
    requests = resp.get_json()["data"]
    assert summary["requests"] == [
        r for r in requests if r["from_user_id"] == alice_id
    ]
    resp = client.get("/api/trades", headers=auth_header(token_a))
    trades = resp.get_json()["data"]
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        rows = conn.execute(
            "SELECT t.id FROM Trade t"
            " JOIN ExchangeRequest r ON r.id = t.request_id"
            " JOIN Item i ON i.id = r.target_item_id"
            " WHERE r.from_user_id = ? OR i.seller_id = ?",
            (alice_id, alice_id),
        ).fetchall()
    alice_trade_ids = set(r["id"] for r in rows)
    assert summary["trades"] == [
        t for t in trades if t["id"] in alice_trade_ids
    ]


def test_get_me_items_client(app, client):
    token = register_user(client, "alice")
    add_category(app)
    create_item(client, token)
    resp = client.get("/api/me", headers=auth_header(token))
    user_id = resp.get_json()["id"]
    resp = client.get(
        "/api/me/users/%d/me" % user_id,
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert "items" in body
    assert len(body["items"]) == 1


def test_get_me_requests_client(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    resp = client.get("/api/me", headers=auth_header(token_a))
    user_a_id = resp.get_json()["id"]
    item_id = create_item(client, token_b)
    create_request(client, token_a, item_id)
    resp = client.get(
        "/api/me/users/%d/me" % user_a_id,
        headers=auth_header(token_a),
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert "requests" in body
    assert len(body["requests"]) == 1


def test_get_me_trades_client(app, client):
    token = register_user(client, "alice")
    resp = client.get("/api/me", headers=auth_header(token))
    user_id = resp.get_json()["id"]
    resp = client.get(
        "/api/me/users/%d/me" % user_id,
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert "trades" in body
    assert isinstance(body["trades"], list)


def test_patch_me_accepts_exact_max_lengths(client):
    token = register_user(client, "alice")
    resp = client.patch(
        "/api/me",
        json={"display_name": "x" * 64, "bio": "y" * 255},
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["display_name"] == "x" * 64
    assert body["bio"] == "y" * 255


def test_patch_me_accepts_null_fields(client):
    token = register_user(client, "alice")
    resp = client.patch(
        "/api/me",
        json={"display_name": "Nick", "bio": "Hello"},
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    resp = client.patch(
        "/api/me",
        json={"display_name": None, "bio": None},
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["display_name"] is None
    assert body["bio"] is None
