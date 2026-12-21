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


def add_category(app):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "INSERT INTO Category (name) VALUES ('数码')"
        )
        conn.commit()


def create_item(client, token):
    resp = client.post("/api/items", json={
        "name": "相机",
        "category": "数码",
        "trade_method": "自提",
        "images": [],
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


def setup_pending_request(app, client):
    token_seller = register_user(client, "seller")
    token_buyer = register_user(client, "buyer")
    add_category(app)
    item_id = create_item(client, token_seller)
    request_id = create_request(client, token_buyer, item_id)
    return token_seller, token_buyer, item_id, request_id


def setup_accepted_request(app, client):
    token_seller, token_buyer, item_id, request_id = (
        setup_pending_request(app, client)
    )
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token_seller),
    )
    assert resp.status_code == 200
    resp = client.get("/api/trades", headers=auth_header(token_seller))
    body = resp.get_json()
    trade_id = body["data"][0]["id"]
    return token_seller, token_buyer, item_id, request_id, trade_id


def complete_trade(app, client, token, trade_id):
    resp = client.patch(
        "/api/trades/%d" % trade_id,
        json={"action": "accept"},
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    resp = client.post(
        "/api/trades/%d/complete" % trade_id,
        headers=auth_header(token),
    )
    assert resp.status_code == 200


def test_requests_page_shows_own_requests(app, client):
    token_seller, token_buyer, item_id, request_id = (
        setup_pending_request(app, client)
    )
    resp = client.get("/requests", headers=auth_header(token_seller))
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "相机" in data


def test_requests_page_outsider_sees_nothing(app, client):
    setup_pending_request(app, client)
    token_carol = register_user(client, "carol")
    resp = client.get("/requests", headers=auth_header(token_carol))
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "暂无请求" in data


def test_trades_page_shows_own_trades(app, client):
    token_seller, token_buyer, item_id, request_id, trade_id = (
        setup_accepted_request(app, client)
    )
    resp = client.get("/trades", headers=auth_header(token_seller))
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "待处理" in data


def test_trades_page_outsider_sees_nothing(app, client):
    setup_accepted_request(app, client)
    token_carol = register_user(client, "carol")
    resp = client.get("/trades", headers=auth_header(token_carol))
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "暂无交易" in data


def test_request_status_filter(app, client):
    token_seller, token_buyer, item_id, request_id = (
        setup_pending_request(app, client)
    )
    resp = client.get(
        "/requests?status=待处理", headers=auth_header(token_seller)
    )
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "相机" in data
    resp = client.get(
        "/requests?status=已接受", headers=auth_header(token_seller)
    )
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "暂无匹配记录" in data


def test_trade_status_filter(app, client):
    token_seller, token_buyer, item_id, request_id, trade_id = (
        setup_accepted_request(app, client)
    )
    complete_trade(app, client, token_seller, trade_id)
    resp = client.get(
        "/trades?status=已完成", headers=auth_header(token_seller)
    )
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "已完成" in data
    resp = client.get(
        "/trades?status=待处理", headers=auth_header(token_seller)
    )
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "暂无匹配记录" in data
