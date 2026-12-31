import pytest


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


def create_item(client, token, name="Desk"):
    resp = client.post("/api/items", json={
        "name": name,
        "category": "books",
        "trade_method": "自提",
        "images": [],
        "province": "浙江省",
        "city": "杭州市",
        "district": "西湖区",
        "street": "文新街道",
    }, headers=auth_header(token))
    assert resp.status_code == 201
    return resp.get_json()["id"]


def create_request(client, token, item_id):
    resp = client.post("/api/requests", json={
        "target_item_id": item_id,
        "request_type": "成交",
        "trade_method": "自提",
    }, headers=auth_header(token))
    assert resp.status_code == 201
    return resp.get_json()["id"]


def post_message(client, token, request_id, content):
    return client.post(
        "/api/requests/%d/messages" % request_id,
        json={"content": content},
        headers=auth_header(token),
    )


def thread(client, token, request_id):
    resp = client.get(
        "/api/requests/%d/messages" % request_id,
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    return resp.get_json()


def notifications(client, token):
    resp = client.get("/api/notifications", headers=auth_header(token))
    assert resp.status_code == 200
    return resp.get_json()["data"]


def insert_notification(app, recipient_id, actor_id, event_type,
                        related_type, related_id):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "INSERT INTO Notification (recipient_id, actor_id,"
            " event_type, content, related_type, related_id, is_read)"
            " VALUES (?, ?, ?, 'x', ?, ?, 0)",
            (recipient_id, actor_id, event_type,
             related_type, related_id),
        )
        conn.commit()
        return conn.execute(
            "SELECT MAX(id) AS id FROM Notification"
        ).fetchone()["id"]


def user_id(app, username):
    with app.app_context():
        from app.db import get_db

        row = get_db().execute(
            'SELECT id FROM "User" WHERE username = ?', (username,)
        ).fetchone()
    return row["id"]


def reply(client, token, nid, content="好的"):
    return client.post(
        "/api/notifications/%d/reply" % nid,
        json={"content": content},
        headers=auth_header(token),
    )


@pytest.fixture
def parties(app, client):
    """Seller with an item, a requester with a pending request."""
    add_category(app)
    seller = register_user(client, "seller")
    requester = register_user(client, "requester")
    outsider = register_user(client, "outsider")
    item_id = create_item(client, seller)
    request_id = create_request(client, requester, item_id)
    return {
        "seller": seller,
        "requester": requester,
        "outsider": outsider,
        "item_id": item_id,
        "request_id": request_id,
        "seller_id": user_id(app, "seller"),
        "requester_id": user_id(app, "requester"),
    }


# --- 线程读写与参与资格（验收 4、5、6） ---


def test_participants_can_read_and_post(client, parties):
    request_id = parties["request_id"]
    first = post_message(
        client, parties["requester"], request_id, "什么时候方便？"
    )
    assert first.status_code == 201
    second = post_message(
        client, parties["seller"], request_id, "周六上午"
    )
    assert second.status_code == 201
    body = thread(client, parties["seller"], request_id)
    assert body["total"] == 2
    assert [m["content"] for m in body["data"]] == [
        "什么时候方便？", "周六上午",
    ]
    assert [m["sender_name"] for m in body["data"]] == [
        "requester", "seller",
    ]
    keys = [(m["created_at"], m["id"]) for m in body["data"]]
    assert keys == sorted(keys)


def test_non_participant_cannot_read_or_post(client, parties):
    request_id = parties["request_id"]
    post_message(client, parties["requester"], request_id, "在吗")
    resp = client.get(
        "/api/requests/%d/messages" % request_id,
        headers=auth_header(parties["outsider"]),
    )
    assert resp.status_code == 403
    resp = post_message(
        client, parties["outsider"], request_id, "我也要"
    )
    assert resp.status_code == 403
    assert thread(client, parties["seller"], request_id)["total"] == 1


def test_missing_request_returns_404(client, parties):
    resp = client.get(
        "/api/requests/999/messages",
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 404
    resp = post_message(client, parties["seller"], 999, "hi")
    assert resp.status_code == 404


def test_thread_requires_token(client, parties):
    request_id = parties["request_id"]
    assert client.get(
        "/api/requests/%d/messages" % request_id
    ).status_code == 401
    assert client.post(
        "/api/requests/%d/messages" % request_id,
        json={"content": "hi"},
    ).status_code == 401


def test_post_notifies_the_other_side(client, parties):
    request_id = parties["request_id"]
    post_message(client, parties["seller"], request_id, "周六上午")
    inbox = notifications(client, parties["requester"])
    assert len(inbox) == 1
    assert inbox[0]["event_type"] == "message"
    assert inbox[0]["related_type"] == "request"
    assert inbox[0]["related_id"] == request_id
    seller_events = [
        n["event_type"] for n in notifications(client, parties["seller"])
    ]
    assert "message" not in seller_events


@pytest.mark.parametrize("content", ["", None, 5])
def test_empty_content_is_rejected(client, parties, content):
    resp = post_message(
        client, parties["seller"], parties["request_id"], content
    )
    assert resp.status_code == 400
    assert thread(client, parties["seller"], parties["request_id"]) == {
        "data": [], "total": 0,
    }


def test_content_length_is_bounded(client, parties):
    request_id = parties["request_id"]
    resp = post_message(client, parties["seller"], request_id, "x" * 1001)
    assert resp.status_code == 422
    resp = post_message(client, parties["seller"], request_id, "x" * 1000)
    assert resp.status_code == 201


# --- 通知回复（验收 7、8、9） ---


def test_reply_requires_recipient(client, parties):
    nid = notifications(client, parties["seller"])[0]["id"]
    # 请求发起人是通知的 actor，但不是接收方
    resp = reply(client, parties["requester"], nid)
    assert resp.status_code == 403
    resp = reply(client, parties["outsider"], nid)
    assert resp.status_code == 403
    assert thread(client, parties["seller"], parties["request_id"]) == {
        "data": [], "total": 0,
    }


def test_reply_creates_no_reply_notification(client, parties):
    nid = notifications(client, parties["seller"])[0]["id"]
    resp = reply(client, parties["seller"], nid)
    assert resp.status_code == 201
    events = [
        n["event_type"]
        for n in notifications(client, parties["requester"])
    ]
    assert events == ["message"]
    assert "reply" not in events


def test_reply_to_notification_without_context_returns_404(
    app, client, parties
):
    nid = insert_notification(
        app, parties["seller_id"], parties["requester_id"],
        "system", "user", parties["requester_id"],
    )
    resp = reply(client, parties["seller"], nid)
    assert resp.status_code == 404
    assert thread(client, parties["seller"], parties["request_id"]) == {
        "data": [], "total": 0,
    }


def test_reply_resolves_trade_notification(client, parties):
    request_id = parties["request_id"]
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 200
    trades = client.get(
        "/api/trades", headers=auth_header(parties["seller"])
    )
    trade_id = trades.get_json()["data"][0]["id"]
    resp = client.patch(
        "/api/trades/%d" % trade_id,
        json={"action": "accept"},
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 200
    resp = client.post(
        "/api/trades/%d/complete" % trade_id,
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 200
    trade_note = [
        n for n in notifications(client, parties["requester"])
        if n["related_type"] == "trade"
    ][0]
    resp = reply(client, parties["requester"], trade_note["id"], "已收到")
    assert resp.status_code == 201
    body = thread(client, parties["seller"], request_id)
    assert [m["content"] for m in body["data"]] == ["已收到"]


def test_reply_resolves_legacy_item_notification(app, client, parties):
    nid = insert_notification(
        app, parties["seller_id"], parties["requester_id"],
        "request_created", "item", parties["item_id"],
    )
    resp = reply(client, parties["seller"], nid, "可以")
    assert resp.status_code == 201
    assert resp.get_json()["request_id"] == parties["request_id"]


def test_reply_resolves_legacy_reply_chain(app, client, parties):
    root = insert_notification(
        app, parties["seller_id"], parties["requester_id"],
        "request_created", "item", parties["item_id"],
    )
    first = insert_notification(
        app, parties["requester_id"], parties["seller_id"],
        "reply", "notification", root,
    )
    second = insert_notification(
        app, parties["seller_id"], parties["requester_id"],
        "reply", "notification", first,
    )
    resp = reply(client, parties["seller"], second, "好的")
    assert resp.status_code == 201
    assert resp.get_json()["request_id"] == parties["request_id"]


# --- 拒绝 / 取消后仍可发言（验收 10） ---


def test_messages_allowed_after_reject_and_cancel(client, parties):
    request_id = parties["request_id"]
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "reject"},
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 200
    assert post_message(
        client, parties["requester"], request_id, "为什么？"
    ).status_code == 201
    assert post_message(
        client, parties["seller"], request_id, "已有人先约了"
    ).status_code == 201
    second_id = create_request(
        client, parties["outsider"], parties["item_id"]
    )
    resp = client.post(
        "/api/requests/%d/cancel" % second_id,
        headers=auth_header(parties["outsider"]),
    )
    assert resp.status_code == 200
    assert post_message(
        client, parties["outsider"], second_id, "打扰了"
    ).status_code == 201
    assert thread(client, parties["seller"], request_id)["total"] == 2


# --- 页面（验收 12） ---


def test_thread_page_shows_context(client, web_login, parties):
    request_id = parties["request_id"]
    post_message(client, parties["requester"], request_id, "什么时候方便？")
    web_login("seller")
    resp = client.get("/requests/%d/messages" % request_id)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "协商对话" in body
    assert "Desk" in body
    assert "直接申领" in body
    assert "自提" in body
    assert "待处理" in body
    assert "尚未创建" in body
    assert "requester" in body
    assert "什么时候方便？" in body
    assert 'action="/requests/%d/messages"' % request_id in body


def test_thread_page_forbidden_for_outsider(client, web_login, parties):
    web_login("outsider")
    resp = client.get("/requests/%d/messages" % parties["request_id"])
    assert resp.status_code == 403
    assert resp.headers["Content-Type"].startswith("text/html")
    assert "Not a participant of this request" in resp.get_data(
        as_text=True
    )


def test_web_post_message(client, web_login, parties):
    request_id = parties["request_id"]
    web_login("seller")
    resp = client.post(
        "/requests/%d/messages" % request_id,
        data={"content": "周六上午"},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/requests/%d/messages" % request_id
    body = client.get("/requests/%d/messages" % request_id).get_data(
        as_text=True
    )
    assert "周六上午" in body
    assert "seller" in body


def test_web_empty_message_shows_error(client, web_login, parties):
    web_login("seller")
    resp = client.post(
        "/requests/%d/messages" % parties["request_id"],
        data={"content": ""},
    )
    assert resp.status_code == 200
    assert "must be a non-empty string" in resp.get_data(as_text=True)


def test_notifications_page_links_to_thread(
    app, client, web_login, parties
):
    request_id = parties["request_id"]
    insert_notification(
        app, parties["seller_id"], parties["requester_id"],
        "system", "user", parties["requester_id"],
    )
    web_login("seller")
    body = client.get("/notifications").get_data(as_text=True)
    assert 'href="/requests/%d/messages"' % request_id in body
    assert body.count("查看协商") == 1


def test_requests_page_links_to_thread(client, web_login, parties):
    web_login("seller")
    body = client.get("/requests").get_data(as_text=True)
    assert 'href="/requests/%d/messages"' % parties["request_id"] in body


def test_web_notification_reply_goes_to_thread(
    client, web_login, parties
):
    nid = notifications(client, parties["seller"])[0]["id"]
    web_login("seller")
    resp = client.post(
        "/notifications/%d/reply" % nid, data={"content": "可以"}
    )
    assert resp.status_code == 302
    assert resp.headers["Location"] == (
        "/requests/%d/messages" % parties["request_id"]
    )
    body = thread(client, parties["requester"], parties["request_id"])
    assert [m["content"] for m in body["data"]] == ["可以"]


def test_notifications_page_resolves_all_context_types(
    app, client, web_login, parties
):
    request_id = parties["request_id"]
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 200
    trade_id = client.get(
        "/api/trades", headers=auth_header(parties["seller"])
    ).get_json()["data"][0]["id"]
    outsider_id = user_id(app, "outsider")
    parent_nid = insert_notification(
        app, outsider_id, parties["requester_id"], "request_created",
        "request", request_id,
    )
    insert_notification(
        app, outsider_id, parties["requester_id"], "trade_completed",
        "trade", trade_id,
    )
    insert_notification(
        app, outsider_id, parties["requester_id"], "legacy_item",
        "item", parties["item_id"],
    )
    insert_notification(
        app, outsider_id, parties["requester_id"], "legacy_reply",
        "notification", parent_nid,
    )
    insert_notification(
        app, outsider_id, parties["requester_id"], "dangling_reply",
        "notification", 999999,
    )
    insert_notification(
        app, outsider_id, parties["requester_id"], "unknown_context",
        "user", parties["requester_id"],
    )
    web_login("outsider")
    body = client.get("/notifications").get_data(as_text=True)
    assert body.count(
        'href="/requests/%d/messages"' % request_id
    ) == 4
    assert body.count("查看协商") == 4


def test_mark_read_missing_notification_returns_404(client):
    token = register_user(client, "alice")
    resp = client.patch(
        "/api/notifications/999999/read", headers=auth_header(token)
    )
    assert resp.status_code == 404


def test_reply_missing_notification_returns_404(client):
    token = register_user(client, "alice")
    resp = client.post(
        "/api/notifications/999999/reply",
        json={"content": "hi"},
        headers=auth_header(token),
    )
    assert resp.status_code == 404


def test_reply_by_recipient_not_participant_returns_403(
    app, client, parties
):
    nid = insert_notification(
        app, user_id(app, "outsider"), parties["seller_id"],
        "message", "request", parties["request_id"],
    )
    resp = reply(client, parties["outsider"], nid)
    assert resp.status_code == 403
    assert thread(
        client, parties["seller"], parties["request_id"]
    ) == {"data": [], "total": 0}
