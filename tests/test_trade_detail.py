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


def test_trade_detail_page_returns_200_and_shows_info(
    app, client, web_login
):
    _, _, _, _, trade_id = setup_completed_trade(app, client)
    web_login("alice")
    resp = client.get("/trades/%d" % trade_id)
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "交易详情" in data
    assert "Desk" in data
    assert "已完成" in data
    assert 'action="/trades/%d/review"' % trade_id in data


def test_trade_detail_shows_trust_and_reviews(app, client, web_login):
    _, _, token_requester, _, trade_id = setup_completed_trade(app, client)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 5, "comment": "great"},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 201
    web_login("alice")
    resp = client.get("/trades/%d" % trade_id)
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "great" in data
    assert "5.0" in data
    assert "1 条" in data


def test_review_form_post_success_redirects(app, client, web_login):
    _, _, _, _, trade_id = setup_completed_trade(app, client)
    web_login("bob")
    resp = client.post(
        "/trades/%d/review" % trade_id,
        data={"rating": "5", "comment": "nice"},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/trades/%d" % trade_id)
    web_login("alice")
    resp = client.get("/trades/%d" % trade_id)
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "nice" in data


def test_duplicate_review_shows_error(app, client, web_login):
    _, _, token_requester, _, trade_id = setup_completed_trade(app, client)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 5},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 201
    web_login("bob")
    resp = client.post(
        "/trades/%d/review" % trade_id,
        data={"rating": "4", "comment": "again"},
    )
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "Already reviewed this trade" in data


def test_anonymous_review_redirects_to_login(app, client):
    _, _, _, _, trade_id = setup_completed_trade(app, client)
    resp = client.post(
        "/trades/%d/review" % trade_id,
        data={"rating": "5", "comment": "hi"},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"


def test_non_participant_cannot_view_or_review_trade(
    app, client, web_login
):
    _, _, _, _, trade_id = setup_completed_trade(app, client)
    register_user(client, "carol")
    web_login("carol")
    resp = client.get("/trades/%d" % trade_id)
    assert resp.status_code == 403
    assert resp.headers["Content-Type"].startswith("text/html")
    assert "Not a participant of this trade" in resp.data.decode()
    resp = client.post(
        "/trades/%d/review" % trade_id,
        data={"rating": "5", "comment": "hi"},
    )
    assert resp.status_code == 403
    assert "Only trade participants can review" in resp.data.decode()


def test_review_before_completion_renders_error(app, client, web_login):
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
    trade_id = client.get(
        "/api/trades", headers=auth_header(token_owner)
    ).get_json()["data"][0]["id"]
    web_login("bob")
    resp = client.post(
        "/trades/%d/review" % trade_id, data={"rating": "5"}
    )
    assert resp.status_code == 200
    assert "Trade must be completed before review" in resp.data.decode()


def test_review_invalid_rating_renders_error(app, client, web_login):
    _, _, _, _, trade_id = setup_completed_trade(app, client)
    web_login("bob")
    resp = client.post(
        "/trades/%d/review" % trade_id, data={"rating": "9"}
    )
    assert resp.status_code == 200
    assert "Invalid rating" in resp.data.decode()


def test_owner_review_records_requester_as_reviewee(
    app, client, web_login
):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_completed_trade(app, client)
    web_login("alice")
    resp = client.post(
        "/trades/%d/review" % trade_id,
        data={"rating": "4", "comment": "爽快"},
    )
    assert resp.status_code == 302
    reviews = client.get(
        "/api/users/%d/reviews" % user_requester["id"]
    ).get_json()
    assert reviews["total"] == 1
    assert reviews["data"][0]["rating"] == 4
