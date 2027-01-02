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


def test_request_creation_creates_notification(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    item_id = create_item(client, token_a)
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": item_id,
            "request_type": "成交",
            "trade_method": "自提",
        },
        headers=auth_header(token_b),
    )
    assert resp.status_code == 201
    list_resp = client.get(
        "/api/notifications", headers=auth_header(token_a)
    )
    body = list_resp.get_json()
    assert body["total"] == 1
    assert body["data"][0]["event_type"] == "request_created"


def test_respond_accept_creates_notification(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    item_id = create_item(client, token_a)
    request_id = create_request(client, token_b, item_id)
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token_a),
    )
    assert resp.status_code == 200
    list_resp = client.get(
        "/api/notifications", headers=auth_header(token_b)
    )
    body = list_resp.get_json()
    assert body["total"] == 1
    assert body["data"][0]["event_type"] == "request_accepted"


def test_request_cancel_creates_notification(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    item_id = create_item(client, token_a)
    request_id = create_request(client, token_b, item_id)
    resp = client.post(
        "/api/requests/%d/cancel" % request_id,
        headers=auth_header(token_b),
    )
    assert resp.status_code == 200
    list_resp = client.get(
        "/api/notifications", headers=auth_header(token_a)
    )
    body = list_resp.get_json()
    assert body["total"] == 2
    assert body["data"][0]["event_type"] == "request_cancelled"


def test_trade_complete_creates_notification(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    item_id = create_item(client, token_a)
    request_id = create_request(client, token_b, item_id)
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token_a),
    )
    assert resp.status_code == 200
    trade_resp = client.get("/api/trades", headers=auth_header(token_a))
    trade_id = trade_resp.get_json()["data"][0]["id"]
    resp = client.patch(
        "/api/trades/%d" % trade_id,
        json={"action": "accept"},
        headers=auth_header(token_a),
    )
    assert resp.status_code == 200
    resp = client.post(
        "/api/trades/%d/complete" % trade_id,
        headers=auth_header(token_a),
    )
    assert resp.status_code == 200
    list_resp = client.get(
        "/api/notifications", headers=auth_header(token_b)
    )
    body = list_resp.get_json()
    assert body["total"] == 2
    assert body["data"][0]["event_type"] == "trade_completed"


def test_list_notifications_and_mark_read(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    item_id = create_item(client, token_a)
    create_request(client, token_b, item_id)
    list_resp = client.get(
        "/api/notifications", headers=auth_header(token_a)
    )
    body = list_resp.get_json()
    assert body["total"] == 1
    nid = body["data"][0]["id"]
    patch_resp = client.patch(
        "/api/notifications/%d/read" % nid,
        headers=auth_header(token_a),
    )
    assert patch_resp.status_code == 200
    list_resp = client.get(
        "/api/notifications", headers=auth_header(token_a)
    )
    body = list_resp.get_json()
    assert body["data"][0]["is_read"] == 1


def test_reply_appends_message_to_request_thread(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    item_id = create_item(client, token_a)
    request_id = create_request(client, token_b, item_id)
    list_resp = client.get(
        "/api/notifications", headers=auth_header(token_a)
    )
    original = list_resp.get_json()["data"][0]
    assert original["related_type"] == "request"
    assert original["related_id"] == request_id
    resp = client.post(
        "/api/notifications/%d/reply" % original["id"],
        json={"content": "收到"},
        headers=auth_header(token_a),
    )
    assert resp.status_code == 201
    message = resp.get_json()
    assert message["request_id"] == request_id
    assert message["sender_id"] == original["recipient_id"]
    thread = client.get(
        "/api/requests/%d/messages" % request_id,
        headers=auth_header(token_b),
    )
    assert [m["content"] for m in thread.get_json()["data"]] == ["收到"]
    list_resp = client.get(
        "/api/notifications", headers=auth_header(token_b)
    )
    body = list_resp.get_json()
    assert body["total"] == 1
    assert body["data"][0]["event_type"] == "message"
    assert body["data"][0]["recipient_id"] == original["actor_id"]


def test_notification_failure_does_not_break_request_flow(
    app, client, monkeypatch
):
    import app.notifications as notifications_module

    def raise_runtime_error():
        raise RuntimeError("simulated notification failure")

    monkeypatch.setattr(
        notifications_module, "get_db", raise_runtime_error
    )
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    item_id = create_item(client, token_a)
    request_id = create_request(client, token_b, item_id)
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token_a),
    )
    assert resp.status_code == 200
    resp = client.get("/api/trades", headers=auth_header(token_a))
    body = resp.get_json()
    assert body["total"] >= 1


def test_non_recipient_cannot_mark_read(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    item_id = create_item(client, token_a)
    create_request(client, token_b, item_id)
    list_resp = client.get(
        "/api/notifications", headers=auth_header(token_a)
    )
    body = list_resp.get_json()
    assert body["total"] == 1
    nid = body["data"][0]["id"]
    resp = client.patch(
        "/api/notifications/%d/read" % nid,
        headers=auth_header(token_b),
    )
    assert resp.status_code == 403
    list_resp = client.get(
        "/api/notifications", headers=auth_header(token_a)
    )
    body = list_resp.get_json()
    assert body["data"][0]["is_read"] == 0


def test_mark_notification_read_idempotent(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    item_id = create_item(client, token_a)
    create_request(client, token_b, item_id)
    list_resp = client.get(
        "/api/notifications", headers=auth_header(token_a)
    )
    nid = list_resp.get_json()["data"][0]["id"]
    first = client.patch(
        "/api/notifications/%d/read" % nid,
        headers=auth_header(token_a),
    )
    assert first.status_code == 200
    assert first.get_json()["is_read"] == 1
    second = client.patch(
        "/api/notifications/%d/read" % nid,
        headers=auth_header(token_a),
    )
    assert second.status_code == 200
    assert second.get_json()["is_read"] == 1


def test_notification_list_ordering_and_total(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    item_id = create_item(client, token_a)
    request_id = create_request(client, token_b, item_id)
    resp = client.post(
        "/api/requests/%d/cancel" % request_id,
        headers=auth_header(token_b),
    )
    assert resp.status_code == 200
    create_request(client, token_b, item_id)
    list_resp = client.get(
        "/api/notifications", headers=auth_header(token_a)
    )
    body = list_resp.get_json()
    assert body["total"] == 3
    assert len(body["data"]) == body["total"]
    keys = [(n["created_at"], n["id"]) for n in body["data"]]
    assert keys == sorted(keys, reverse=True)


def test_count_unread_for_returns_zero_when_none(app, client):
    from app.notifications import count_unread_for
    with app.app_context():
        assert count_unread_for(1) == 0


def test_count_unread_for_counts_unread_notifications(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    item_id = create_item(client, token_a)
    create_request(client, token_b, item_id)
    from app.notifications import count_unread_for
    with app.app_context():
        assert count_unread_for(1) == 1
        assert count_unread_for(2) == 0


def test_count_unread_for_excludes_read_notifications(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    add_category(app)
    item_id = create_item(client, token_a)
    create_request(client, token_b, item_id)
    list_resp = client.get(
        "/api/notifications", headers=auth_header(token_a)
    )
    nid = list_resp.get_json()["data"][0]["id"]
    client.patch(
        "/api/notifications/%d/read" % nid,
        headers=auth_header(token_a),
    )
    from app.notifications import count_unread_for
    with app.app_context():
        assert count_unread_for(1) == 0
