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


def create_pending_request(app, client):
    token_seller = register_user(client, "seller")
    token_buyer = register_user(client, "buyer")
    add_category(app)
    item = client.post("/api/items", json={
        "name": "相机",
        "category": "books",
        "trade_method": "自提",
        "images": [],
    }, headers=auth_header(token_seller))
    assert item.status_code == 201
    req = client.post("/api/requests", json={
        "target_item_id": item.get_json()["id"],
        "request_type": "成交",
        "trade_method": "自提",
    }, headers=auth_header(token_buyer))
    assert req.status_code == 201
    return req.get_json()["id"]


def test_respond_missing_request_renders_error(client, web_login):
    register_user(client, "alice")
    web_login("alice")
    resp = client.post("/requests/999/respond", data={"respond": "accept"})
    assert resp.status_code == 200
    assert "Request not found" in resp.data.decode()


def test_respond_invalid_value_renders_error(client, web_login):
    register_user(client, "alice")
    web_login("alice")
    resp = client.post("/requests/1/respond", data={"respond": "bogus"})
    assert resp.status_code == 200
    assert "Invalid respond value" in resp.data.decode()


def test_cancel_missing_request_renders_error(client, web_login):
    register_user(client, "alice")
    web_login("alice")
    resp = client.post("/requests/999/cancel")
    assert resp.status_code == 200
    assert "Request not found" in resp.data.decode()


def test_complete_missing_trade_renders_error(client, web_login):
    register_user(client, "alice")
    web_login("alice")
    resp = client.post("/trades/999/complete")
    assert resp.status_code == 200
    assert "Trade not found" in resp.data.decode()


def test_cancel_missing_trade_renders_error(client, web_login):
    register_user(client, "alice")
    web_login("alice")
    resp = client.post("/trades/999/cancel")
    assert resp.status_code == 200
    assert "Trade not found" in resp.data.decode()


def test_respond_by_outsider_renders_error(app, client, web_login):
    request_id = create_pending_request(app, client)
    register_user(client, "carol")
    web_login("carol")
    resp = client.post(
        "/requests/%d/respond" % request_id,
        data={"respond": "accept"},
    )
    assert resp.status_code == 200
    assert (
        "Only the item owner can respond to this request"
        in resp.data.decode()
    )
