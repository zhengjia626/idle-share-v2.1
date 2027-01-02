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


def patch_trade_accept(client, token, trade_id):
    resp = client.patch(
        "/api/trades/%d" % trade_id,
        json={"action": "accept"},
        headers=auth_header(token),
    )
    assert resp.status_code == 200


def test_web_post_item_request_creates_request(app, client, web_login):
    token = register_user(client)
    web_login("alice")
    add_category(app)
    item_id = create_item(client, token)
    resp = client.post(
        "/items/%d/request" % item_id,
        data={"request_type": "成交", "trade_method": "自提"},
    )
    assert resp.status_code == 302
    list_resp = client.get("/requests")
    assert list_resp.status_code == 200
    assert "待处理" in list_resp.data.decode()


def test_web_request_respond_accept(app, client, web_login):
    token = register_user(client)
    web_login("alice")
    add_category(app)
    item_id = create_item(client, token)
    request_id = create_request(client, token, item_id)
    resp = client.post(
        "/requests/%d/respond" % request_id,
        data={"respond": "accept"},
    )
    assert resp.status_code == 302
    list_resp = client.get("/requests")
    assert "已接受" in list_resp.data.decode()


def test_web_request_cancel(app, client, web_login):
    token = register_user(client)
    web_login("alice")
    add_category(app)
    item_id = create_item(client, token)
    request_id = create_request(client, token, item_id)
    resp = client.post("/requests/%d/cancel" % request_id)
    assert resp.status_code == 302
    list_resp = client.get("/requests")
    assert "已取消" in list_resp.data.decode()


def test_web_trade_complete(app, client, web_login):
    token = register_user(client)
    web_login("alice")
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
    resp = client.post("/trades/%d/complete" % trade_id)
    assert resp.status_code == 302
    list_resp = client.get("/trades")
    assert "已完成" in list_resp.data.decode()


def test_web_trade_cancel(app, client, web_login):
    token = register_user(client)
    web_login("alice")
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
    resp = client.post("/trades/%d/cancel" % trade_id)
    assert resp.status_code == 302
    list_resp = client.get("/trades")
    assert "已取消" in list_resp.data.decode()
