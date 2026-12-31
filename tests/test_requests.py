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
        "province": "浙江省",
        "city": "杭州市",
        "district": "西湖区",
        "street": "文新街道",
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
            "request_type": "成交",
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


def test_create_request_success(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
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
    body = resp.get_json()
    assert body["status"] == "待处理"
    assert body["request_type"] == "成交"
    assert body["offered_item_id"] is None
    assert body["trade_method"] == "自提"


def test_create_request_missing_fields(app, client):
    token = register_user(client)
    resp = client.post(
        "/api/requests", json={}, headers=auth_header(token)
    )
    assert resp.status_code == 400


def test_create_request_invalid_request_type(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": item_id,
            "request_type": "foo",
            "trade_method": "自提",
        },
        headers=auth_header(token),
    )
    assert resp.status_code == 400


def test_create_request_invalid_trade_method(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": item_id,
            "request_type": "成交",
            "trade_method": "foo",
        },
        headers=auth_header(token),
    )
    assert resp.status_code == 400


def test_create_request_unauthorized(client):
    resp = client.post(
        "/api/requests", json={"target_item_id": 1}
    )
    assert resp.status_code == 401


def test_create_request_item_not_found(app, client):
    token = register_user(client)
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": 9999,
            "request_type": "成交",
            "trade_method": "自提",
        },
        headers=auth_header(token),
    )
    assert resp.status_code == 404


def test_create_request_item_not_active(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    client.post(
        "/api/items/%d/archive" % item_id,
        headers=auth_header(token),
    )
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": item_id,
            "request_type": "成交",
            "trade_method": "自提",
        },
        headers=auth_header(token),
    )
    assert resp.status_code == 404


def test_create_request_duplicate_pending(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    create_request(client, token, item_id)
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": item_id,
            "request_type": "成交",
            "trade_method": "自提",
        },
        headers=auth_header(token),
    )
    assert resp.status_code == 409


def test_create_request_after_cancel(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    request_id = create_request(client, token, item_id)
    client.post(
        "/api/requests/%d/cancel" % request_id,
        headers=auth_header(token),
    )
    create_request(client, token, item_id)


def test_update_request_trade_method_success(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    request_id = create_request(client, token, item_id)
    resp = client.patch(
        "/api/requests/%d" % request_id,
        json={"trade_method": "邮寄"},
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    assert resp.get_json()["trade_method"] == "邮寄"


def test_update_request_invalid_trade_method(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    request_id = create_request(client, token, item_id)
    resp = client.patch(
        "/api/requests/%d" % request_id,
        json={"trade_method": "foo"},
        headers=auth_header(token),
    )
    assert resp.status_code == 400


def test_update_request_not_found(app, client):
    token = register_user(client)
    resp = client.patch(
        "/api/requests/999",
        json={"trade_method": "自提"},
        headers=auth_header(token),
    )
    assert resp.status_code == 404


def test_update_request_not_pending(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    request_id = create_request(client, token, item_id)
    client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token),
    )
    resp = client.patch(
        "/api/requests/%d" % request_id,
        json={"trade_method": "自提"},
        headers=auth_header(token),
    )
    assert resp.status_code == 409


def test_update_request_unauthorized(client):
    resp = client.patch(
        "/api/requests/1", json={"trade_method": "自提"}
    )
    assert resp.status_code == 401


def test_respond_accept(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    request_id = create_request(client, token, item_id)
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "已接受"


def test_respond_reject(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    request_id = create_request(client, token, item_id)
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "reject"},
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "已拒绝"


def test_respond_invalid_value(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    request_id = create_request(client, token, item_id)
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "maybe"},
        headers=auth_header(token),
    )
    assert resp.status_code == 400


def test_respond_not_found(app, client):
    token = register_user(client)
    resp = client.post(
        "/api/requests/999/respond",
        json={"respond": "accept"},
        headers=auth_header(token),
    )
    assert resp.status_code == 404


def test_respond_not_pending(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    request_id = create_request(client, token, item_id)
    client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token),
    )
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "reject"},
        headers=auth_header(token),
    )
    assert resp.status_code == 409


def test_respond_unauthorized(client):
    resp = client.post(
        "/api/requests/1/respond", json={"respond": "accept"}
    )
    assert resp.status_code == 401


def test_cancel_request_success(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    request_id = create_request(client, token, item_id)
    resp = client.post(
        "/api/requests/%d/cancel" % request_id,
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "已取消"


def test_cancel_request_not_found(app, client):
    token = register_user(client)
    resp = client.post(
        "/api/requests/999/cancel", headers=auth_header(token)
    )
    assert resp.status_code == 404


def test_cancel_request_not_pending(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    request_id = create_request(client, token, item_id)
    client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token),
    )
    resp = client.post(
        "/api/requests/%d/cancel" % request_id,
        headers=auth_header(token),
    )
    assert resp.status_code == 409


def test_cancel_request_unauthorized(client):
    resp = client.post("/api/requests/1/cancel")
    assert resp.status_code == 401


def test_list_requests_structure(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    create_request(client, token, item_id)
    resp = client.get("/api/requests", headers=auth_header(token))
    assert resp.status_code == 200
    body = resp.get_json()
    assert set(body.keys()) >= {"data", "page", "per_page", "total"}
    assert body["total"] == 1
    assert len(body["data"]) == 1
    assert body["per_page"] == 20


def test_list_requests_status_filter(app, client):
    token = register_user(client)
    item_id = new_item(app, client, token)
    request_id = create_request(client, token, item_id)
    client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token),
    )
    resp = client.get(
        "/api/requests", query_string={"status": "已接受"},
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    assert resp.get_json()["total"] == 1
    resp = client.get(
        "/api/requests", query_string={"status": "待处理"},
        headers=auth_header(token),
    )
    assert resp.get_json()["total"] == 0


def test_list_requests_invalid_pagination(app, client):
    token = register_user(client)
    resp = client.get(
        "/api/requests?page=0", headers=auth_header(token)
    )
    assert resp.status_code == 400
    resp = client.get(
        "/api/requests?per_page=abc", headers=auth_header(token)
    )
    assert resp.status_code == 400
    resp = client.get(
        "/api/requests?per_page=200", headers=auth_header(token)
    )
    assert resp.status_code == 400


def test_list_requests_invalid_status(app, client):
    token = register_user(client)
    resp = client.get(
        "/api/requests?status=bogus", headers=auth_header(token)
    )
    assert resp.status_code == 400


def test_list_requests_excludes_other_users(app, client):
    token_a = register_user(client, "alice")
    token_b = register_user(client, "bob")
    item_id = new_item(app, client, token_b)
    create_request(client, token_b, item_id)
    list_a = client.get("/api/requests", headers=auth_header(token_a))
    assert list_a.get_json()["total"] == 0
    list_b = client.get("/api/requests", headers=auth_header(token_b))
    assert list_b.get_json()["total"] == 1


def test_list_requests_paginates_at_twenty(app, client):
    token = register_user(client, "pager")
    add_category(app)
    for i in range(21):
        resp = create_item(client, token, name="Item %d" % i)
        assert resp.status_code == 201
        create_request(client, token, resp.get_json()["id"])
    first = client.get(
        "/api/requests?page=1",
        headers=auth_header(token),
    ).get_json()
    assert first["total"] == 21
    assert first["per_page"] == 20
    assert len(first["data"]) == 20
    second = client.get(
        "/api/requests?page=2",
        headers=auth_header(token),
    ).get_json()
    assert second["total"] == 21
    assert len(second["data"]) == 1
    ids_first = {row["id"] for row in first["data"]}
    ids_second = {row["id"] for row in second["data"]}
    assert ids_first.isdisjoint(ids_second)
