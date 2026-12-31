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
        "province": "浙江省",
        "city": "杭州市",
        "district": "西湖区",
        "street": "文新街道",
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


def create_item_via_api(client, token, name="相机"):
    resp = client.post("/api/items", json={
        "name": name,
        "category": "books",
        "trade_method": "自提",
        "images": [],
        "province": "浙江省", "city": "杭州市", "district": "西湖区",
    }, headers=auth_header(token))
    assert resp.status_code == 201
    return resp.get_json()["id"]


def test_create_item_page_saves_description(app, client, web_login):
    register_user(client, "alice")
    add_category(app)
    web_login("alice")
    resp = client.post("/items/new", data={
        "name": "台灯",
        "category": "books",
        "trade_method": "自提",
        "description": "九成新",
        "province": "浙江省", "city": "杭州市", "district": "西湖区",
    })
    assert resp.status_code == 302
    detail = client.get(resp.headers["Location"]).data.decode()
    assert "九成新" in detail


def test_create_item_page_invalid_trade_method_returns_400(
    app, client, web_login
):
    register_user(client, "alice")
    add_category(app)
    web_login("alice")
    resp = client.post("/items/new", data={
        "name": "台灯",
        "category": "books",
        "trade_method": "空投",
        "province": "浙江省", "city": "杭州市", "district": "西湖区",
    })
    assert resp.status_code == 400
    assert "Invalid trade_method" in resp.data.decode()


def test_update_item_page_empty_name_renders_error(
    app, client, web_login
):
    token = register_user(client, "alice")
    add_category(app)
    item_id = create_item_via_api(client, token)
    web_login("alice")
    resp = client.post("/items/%d/edit" % item_id, data={
        "name": "",
        "category": "books",
        "trade_method": "自提",
    })
    assert resp.status_code == 200
    assert "Missing required field" in resp.data.decode()


def test_update_item_page_invalid_trade_method_renders_error(
    app, client, web_login
):
    token = register_user(client, "alice")
    add_category(app)
    item_id = create_item_via_api(client, token)
    web_login("alice")
    resp = client.post("/items/%d/edit" % item_id, data={
        "name": "台灯",
        "category": "books",
        "trade_method": "空投",
    })
    assert resp.status_code == 200
    assert "Invalid trade_method" in resp.data.decode()


def test_update_archived_item_page_renders_error(
    app, client, web_login
):
    token = register_user(client, "alice")
    add_category(app)
    item_id = create_item_via_api(client, token)
    archived = client.post(
        "/api/items/%d/archive" % item_id, headers=auth_header(token)
    )
    assert archived.status_code == 200
    web_login("alice")
    resp = client.post("/items/%d/edit" % item_id, data={
        "name": "台灯",
        "category": "books",
        "trade_method": "自提",
    })
    assert resp.status_code == 200
    assert "Only active items can be edited" in resp.data.decode()


def test_delete_item_page_by_outsider_renders_error(
    app, client, web_login
):
    token = register_user(client, "alice")
    register_user(client, "bob")
    add_category(app)
    item_id = create_item_via_api(client, token)
    web_login("bob")
    resp = client.post("/items/%d/delete" % item_id)
    assert resp.status_code == 200
    assert "Not the item owner" in resp.data.decode()


def test_login_missing_password_returns_400(client):
    register_user(client, "alice")
    resp = client.post("/login", data={"username": "alice"})
    assert resp.status_code == 400
    assert "Missing username or password" in resp.data.decode()


def test_register_missing_fields_returns_400(client):
    resp = client.post("/register", data={})
    assert resp.status_code == 400
    assert "Missing required fields" in resp.data.decode()


def test_create_request_page_invalid_trade_method_renders_error(
    app, client, web_login
):
    token = register_user(client, "alice")
    register_user(client, "bob")
    add_category(app)
    item_id = create_item_via_api(client, token)
    web_login("bob")
    resp = client.post("/items/%d/request" % item_id, data={
        "request_type": "成交",
        "trade_method": "空投",
    })
    assert resp.status_code == 400
    assert "Invalid trade_method" in resp.data.decode()


def test_create_request_page_invalid_offered_item_id_returns_400(
    app, client, web_login
):
    token = register_user(client, "alice")
    register_user(client, "bob")
    add_category(app)
    item_id = create_item_via_api(client, token)
    web_login("bob")
    resp = client.post("/items/%d/request" % item_id, data={
        "request_type": "成交",
        "trade_method": "自提",
        "offered_item_id": "abc",
    })
    assert resp.status_code == 400
    assert "Invalid offered_item_id" in resp.data.decode()


def test_requests_page_ignores_invalid_status(client, web_login):
    register_user(client, "alice")
    web_login("alice")
    resp = client.get("/requests?status=bogus")
    assert resp.status_code == 200


def test_trades_page_ignores_invalid_status(client, web_login):
    register_user(client, "alice")
    web_login("alice")
    resp = client.get("/trades?status=bogus")
    assert resp.status_code == 200


def test_thread_page_renders_swap_context(app, client, web_login):
    token_seller = register_user(client, "seller")
    token_buyer = register_user(client, "buyer")
    add_category(app)
    target_id = create_item_via_api(client, token_seller, name="相机")
    offered_id = create_item_via_api(client, token_buyer, name="吉他")
    req = client.post("/api/requests", json={
        "target_item_id": target_id,
        "request_type": "交换",
        "trade_method": "自提",
        "offered_item_id": offered_id,
    }, headers=auth_header(token_buyer))
    assert req.status_code == 201
    request_id = req.get_json()["id"]
    web_login("buyer")
    resp = client.get("/requests/%d/messages" % request_id)
    assert resp.status_code == 200
    assert "相机" in resp.data.decode()


def test_update_me_page_saves_profile(client, web_login):
    register_user(client, "alice")
    web_login("alice")
    resp = client.post("/me", data={
        "display_name": "Alice",
        "bio": "爱折腾",
    })
    assert resp.status_code == 302
    body = client.get("/me").data.decode()
    assert "Alice" in body
    assert "爱折腾" in body


def test_notification_read_missing_renders_error(client, web_login):
    register_user(client, "alice")
    web_login("alice")
    resp = client.post("/notifications/999/read")
    assert resp.status_code == 200
    assert "Notification not found" in resp.data.decode()


def test_reply_missing_notification_renders_error(client, web_login):
    register_user(client, "alice")
    web_login("alice")
    resp = client.post(
        "/notifications/999/reply", data={"content": "在吗"}
    )
    assert resp.status_code == 200
    assert "Notification not found" in resp.data.decode()


def test_index_invalid_page_returns_400(client):
    resp = client.get("/?page=abc")
    assert resp.status_code == 400


def test_trade_page_by_outsider_returns_403(app, client, web_login):
    token_seller = register_user(client, "seller")
    token_buyer = register_user(client, "buyer")
    register_user(client, "outsider")
    add_category(app)
    item_id = create_item_via_api(client, token_seller)
    req = client.post("/api/requests", json={
        "target_item_id": item_id,
        "request_type": "成交",
        "trade_method": "自提",
    }, headers=auth_header(token_buyer))
    assert req.status_code == 201
    request_id = req.get_json()["id"]
    accepted = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token_seller),
    )
    assert accepted.status_code == 200
    trade_id = client.get(
        "/api/trades", headers=auth_header(token_seller)
    ).get_json()["data"][0]["id"]
    web_login("outsider")
    resp = client.get("/trades/%d" % trade_id)
    assert resp.status_code == 403


def test_complete_trade_page_by_outsider_returns_403(
    app, client, web_login
):
    token_seller = register_user(client, "seller")
    token_buyer = register_user(client, "buyer")
    register_user(client, "outsider")
    add_category(app)
    item_id = create_item_via_api(client, token_seller)
    req = client.post("/api/requests", json={
        "target_item_id": item_id,
        "request_type": "成交",
        "trade_method": "自提",
    }, headers=auth_header(token_buyer))
    assert req.status_code == 201
    request_id = req.get_json()["id"]
    accepted = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token_seller),
    )
    assert accepted.status_code == 200
    trade_id = client.get(
        "/api/trades", headers=auth_header(token_seller)
    ).get_json()["data"][0]["id"]
    web_login("outsider")
    resp = client.post("/trades/%d/complete" % trade_id)
    assert resp.status_code == 200
    assert "Not a participant of this trade" in resp.data.decode()


def test_index_blank_filters_are_normalized(client):
    resp = client.get("/?q=%20&category=%20")
    assert resp.status_code == 200
