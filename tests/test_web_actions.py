def register_user(client, username="alice"):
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


def patch_trade_accept(client, token, trade_id):
    resp = client.patch(
        "/api/trades/%d" % trade_id,
        json={"action": "accept"},
        headers=auth_header(token),
    )
    assert resp.status_code == 200


def test_web_post_item_request_creates_request(app, client):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    resp = client.post(
        "/items/%d/request" % item_id,
        data={"request_type": "交换", "trade_method": "自提"},
    )
    assert resp.status_code == 302
    list_resp = client.get("/requests", headers=auth_header(token))
    assert list_resp.status_code == 200
    assert "待处理" in list_resp.data.decode()


def test_web_request_respond_accept(app, client):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    request_id = create_request(client, token, item_id)
    resp = client.post(
        "/requests/%d/respond" % request_id,
        data={"respond": "accept"},
        headers=auth_header(token),
    )
    assert resp.status_code == 302
    list_resp = client.get("/requests", headers=auth_header(token))
    assert "已接受" in list_resp.data.decode()


def test_web_request_cancel(app, client):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    request_id = create_request(client, token, item_id)
    resp = client.post(
        "/requests/%d/cancel" % request_id,
        headers=auth_header(token),
    )
    assert resp.status_code == 302
    list_resp = client.get("/requests", headers=auth_header(token))
    assert "已取消" in list_resp.data.decode()


def test_web_trade_complete(app, client):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    request_id = create_request(client, token, item_id)
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    trade_resp = client.get("/api/trades", headers=auth_header(token))
    trade_id = trade_resp.get_json()["data"][0]["id"]
    patch_trade_accept(client, token, trade_id)
    resp = client.post(
        "/trades/%d/complete" % trade_id, headers=auth_header(token)
    )
    assert resp.status_code == 302
    list_resp = client.get("/trades", headers=auth_header(token))
    assert "已完成" in list_resp.data.decode()


def test_web_trade_cancel(app, client):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    request_id = create_request(client, token, item_id)
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    trade_resp = client.get("/api/trades", headers=auth_header(token))
    trade_id = trade_resp.get_json()["data"][0]["id"]
    patch_trade_accept(client, token, trade_id)
    resp = client.post(
        "/trades/%d/cancel" % trade_id, headers=auth_header(token)
    )
    assert resp.status_code == 302
    list_resp = client.get("/trades", headers=auth_header(token))
    assert "已取消" in list_resp.data.decode()
