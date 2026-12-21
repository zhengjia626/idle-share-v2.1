def register_user(client, username):
    resp = client.post("/api/auth/register", json={
        "username": username,
        "email": username + "@example.com",
        "password": "secret123",
    })
    assert resp.status_code == 201
    body = resp.get_json()
    return body["token"], body["user"]


def auth_header(token):
    return {"Authorization": "Bearer " + token}


def add_category(app):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "INSERT INTO Category (name) VALUES ('books')"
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


def setup_completed_trade(app, client):
    token_owner, user_owner = register_user(client, "alice")
    token_requester, user_requester = register_user(client, "bob")
    add_category(app)
    item_id = create_item(client, token_owner)
    request_id = create_request(client, token_requester, item_id)
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 200
    resp = client.get("/api/trades", headers=auth_header(token_owner))
    trade_id = resp.get_json()["data"][0]["id"]
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "UPDATE Trade SET status = '已完成' WHERE id = ?",
            (trade_id,),
        )
        conn.commit()
    return token_owner, user_owner, token_requester, user_requester, trade_id


def test_trade_detail_page_returns_200_and_shows_info(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_completed_trade(app, client)
    resp = client.get(
        "/trades/%d" % trade_id, headers=auth_header(token_owner)
    )
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "交易详情" in data
    assert "Desk" in data
    assert "已完成" in data
    assert 'action="/trades/%d/review"' % trade_id in data


def test_trade_detail_shows_trust_and_reviews(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_completed_trade(app, client)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 5, "comment": "great"},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 201
    resp = client.get(
        "/trades/%d" % trade_id, headers=auth_header(token_owner)
    )
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "great" in data
    assert "5.0" in data
    assert "1 条" in data


def test_review_form_post_success_redirects(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_completed_trade(app, client)
    resp = client.post(
        "/trades/%d/review" % trade_id,
        data={"rating": "5", "comment": "nice"},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/trades/%d" % trade_id)
    resp = client.get(
        "/trades/%d" % trade_id, headers=auth_header(token_owner)
    )
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "nice" in data


def test_duplicate_review_shows_error(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_completed_trade(app, client)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 5},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 201
    resp = client.post(
        "/trades/%d/review" % trade_id,
        data={"rating": "4", "comment": "again"},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "Already reviewed this trade" in data


def test_guest_review_shows_error(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_completed_trade(app, client)
    resp = client.post(
        "/trades/%d/review" % trade_id,
        data={"rating": "5", "comment": "hi"},
    )
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "Only trade participants can review" in data
