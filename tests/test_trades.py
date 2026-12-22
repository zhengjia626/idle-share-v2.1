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


def create_item(client, token, **overrides):
    payload = {
        "name": "Desk",
        "category": "books",
        "trade_method": "自提",
        "images": [{"url": "http://example.com/desk.jpg"}],
    }
    payload.update(overrides)
    return client.post(
        "/api/items",
        json=payload,
        headers=auth_header(token),
    )


def create_request(client, token, target_item_id):
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": target_item_id,
            "request_type": "交换",
            "trade_method": "自提",
        },
        headers=auth_header(token),
    )
    assert resp.status_code == 201
    return resp.get_json()["id"]


def new_item(app, client, token):
    add_category(app)
    resp = create_item(client, token)
    assert resp.status_code == 201
    return resp.get_json()["id"]


def setup_accepted_request(app, client):
    """Create a request whose target item owner accepts it.

    Returns (token_owner, token_requester, request_id); the
    request becomes 已接受 and a Trade is auto-created.
    """
    token_owner = register_user(client, "alice")
    token_requester = register_user(client, "bob")
    item_id = new_item(app, client, token_owner)
    request_id = create_request(client, token_requester, item_id)
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "已接受"
    return token_owner, token_requester, request_id


def test_trade_created_on_request_accept(app, client):
    token_owner, _, request_id = setup_accepted_request(app, client)
    resp = client.get("/api/trades", headers=auth_header(token_owner))
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["total"] == 1
    trade = body["data"][0]
    assert trade["request_id"] == request_id
    assert trade["status"] == "待处理"


def test_list_trades_requires_auth(client):
    resp = client.get("/api/trades")
    assert resp.status_code == 401


def test_list_trades_invalid_pagination(app, client):
    token = register_user(client)
    resp = client.get("/api/trades?page=0", headers=auth_header(token))
    assert resp.status_code == 400
    resp = client.get("/api/trades?per_page=abc", headers=auth_header(token))
    assert resp.status_code == 400
    resp = client.get("/api/trades?per_page=200", headers=auth_header(token))
    assert resp.status_code == 400


def test_list_trades_invalid_status(app, client):
    token = register_user(client)
    resp = client.get(
        "/api/trades?status=bogus", headers=auth_header(token)
    )
    assert resp.status_code == 400


def test_update_trade_success(app, client):
    token_owner, _, request_id = setup_accepted_request(app, client)
    resp = client.get("/api/trades", headers=auth_header(token_owner))
    trade_id = resp.get_json()["data"][0]["id"]
    resp = client.patch(
        "/api/trades/%d" % trade_id,
        json={"action": "accept"},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "已接受"


def test_update_trade_invalid_action(app, client):
    token_owner, _, _ = setup_accepted_request(app, client)
    resp = client.patch(
        "/api/trades/1",
        json={"action": "foo"},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 400


def test_update_trade_not_pending(app, client):
    token_owner, _, _ = setup_accepted_request(app, client)
    resp = client.patch(
        "/api/trades/1",
        json={"action": "accept"},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 200
    resp = client.patch(
        "/api/trades/1",
        json={"action": "accept"},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 409


def test_update_trade_cancel_from_pending(app, client):
    token_owner, _, _ = setup_accepted_request(app, client)
    resp = client.patch(
        "/api/trades/1",
        json={"action": "cancel"},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "已取消"


def test_complete_success(app, client):
    token_owner, _, _ = setup_accepted_request(app, client)
    resp = client.patch(
        "/api/trades/1",
        json={"action": "accept"},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 200
    resp = client.post(
        "/api/trades/1/complete", headers=auth_header(token_owner)
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["status"] == "已完成"
    assert body["completed_at"] is not None


def test_complete_not_accepted(app, client):
    token_owner, _, _ = setup_accepted_request(app, client)
    resp = client.post(
        "/api/trades/1/complete", headers=auth_header(token_owner)
    )
    assert resp.status_code == 409


def test_complete_twice(app, client):
    token_owner, _, _ = setup_accepted_request(app, client)
    client.patch(
        "/api/trades/1",
        json={"action": "accept"},
        headers=auth_header(token_owner),
    )
    client.post("/api/trades/1/complete", headers=auth_header(token_owner))
    resp = client.post(
        "/api/trades/1/complete", headers=auth_header(token_owner)
    )
    assert resp.status_code == 409


def test_cancel_trade_from_accepted(app, client):
    token_owner, _, _ = setup_accepted_request(app, client)
    client.patch(
        "/api/trades/1",
        json={"action": "accept"},
        headers=auth_header(token_owner),
    )
    resp = client.post(
        "/api/trades/1/cancel", headers=auth_header(token_owner)
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "已取消"


def test_cancel_trade_twice(app, client):
    token_owner, _, _ = setup_accepted_request(app, client)
    client.patch(
        "/api/trades/1",
        json={"action": "accept"},
        headers=auth_header(token_owner),
    )
    client.post("/api/trades/1/cancel", headers=auth_header(token_owner))
    resp = client.post(
        "/api/trades/1/cancel", headers=auth_header(token_owner)
    )
    assert resp.status_code == 409


def test_transitions_pending(app, client):
    token_owner, _, _ = setup_accepted_request(app, client)
    resp = client.get(
        "/api/trades/1/transitions", headers=auth_header(token_owner)
    )
    assert resp.status_code == 200
    assert resp.get_json()["transitions"] == ["accept", "cancel"]


def test_transitions_accepted(app, client):
    token_owner, _, _ = setup_accepted_request(app, client)
    client.patch(
        "/api/trades/1",
        json={"action": "accept"},
        headers=auth_header(token_owner),
    )
    resp = client.get(
        "/api/trades/1/transitions", headers=auth_header(token_owner)
    )
    assert resp.status_code == 200
    assert resp.get_json()["transitions"] == ["complete", "cancel"]


def test_transitions_not_found(client):
    token = register_user(client)
    resp = client.get(
        "/api/trades/999/transitions", headers=auth_header(token)
    )
    assert resp.status_code == 404


def test_trade_not_found(app, client):
    token = register_user(client)
    resp = client.patch(
        "/api/trades/999",
        json={"action": "accept"},
        headers=auth_header(token),
    )
    assert resp.status_code == 404


def test_non_participant_access(app, client):
    token_owner, token_requester, _ = setup_accepted_request(app, client)
    token_other = register_user(client, "carol")
    resp = client.get(
        "/api/trades/1/transitions", headers=auth_header(token_other)
    )
    assert resp.status_code == 401
    resp = client.patch(
        "/api/trades/1",
        json={"action": "accept"},
        headers=auth_header(token_other),
    )
    assert resp.status_code == 401


def test_list_trades_status_filter(app, client):
    token_owner, _, _ = setup_accepted_request(app, client)
    client.patch(
        "/api/trades/1",
        json={"action": "cancel"},
        headers=auth_header(token_owner),
    )
    resp = client.get(
        "/api/trades?status=已取消", headers=auth_header(token_owner)
    )
    assert resp.status_code == 200
    assert resp.get_json()["total"] == 1
    resp = client.get(
        "/api/trades?status=待处理", headers=auth_header(token_owner)
    )
    assert resp.status_code == 200
    assert resp.get_json()["total"] == 0


def test_update_trade_cancel_from_accepted(app, client):
    token_owner, _, _ = setup_accepted_request(app, client)
    resp = client.patch(
        "/api/trades/1",
        json={"action": "accept"},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "已接受"
    resp = client.patch(
        "/api/trades/1",
        json={"action": "cancel"},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "已取消"
    resp = client.patch(
        "/api/trades/1",
        json={"action": "cancel"},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 409


def test_non_participant_cannot_complete_or_cancel(app, client):
    token_owner, _, _ = setup_accepted_request(app, client)
    token_other = register_user(client, "carol")
    resp = client.post(
        "/api/trades/1/complete", headers=auth_header(token_other)
    )
    assert resp.status_code == 401
    resp = client.post(
        "/api/trades/1/cancel", headers=auth_header(token_other)
    )
    assert resp.status_code == 401
    resp = client.get(
        "/api/trades/1/transitions", headers=auth_header(token_other)
    )
    assert resp.status_code == 401


def test_update_trade_cancel_from_accepted_notifies_request_owner(app, client):
    token_owner, token_requester, _ = setup_accepted_request(app, client)
    resp = client.patch(
        "/api/trades/1",
        json={"action": "accept"},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 200
    resp = client.patch(
        "/api/trades/1",
        json={"action": "cancel"},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 200
    resp = client.get(
        "/api/notifications", headers=auth_header(token_requester)
    )
    body = resp.get_json()
    notifs = body["data"]
    cancelled = [n for n in notifs if n["event_type"] == "trade_cancelled"]
    assert len(cancelled) == 1
