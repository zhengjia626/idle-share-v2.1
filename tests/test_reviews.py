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


def setup_trade(app, client, completed):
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
    if completed:
        with app.app_context():
            from app.db import get_db

            conn = get_db()
            conn.execute(
                "UPDATE Trade SET status = '已完成' WHERE id = ?",
                (trade_id,),
            )
            conn.commit()
    return token_owner, user_owner, token_requester, user_requester, trade_id


def test_create_review_success(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_trade(app, client, completed=True)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 5, "comment": "great"},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["rating"] == 5
    assert body["reviewee_id"] == user_owner["id"]
    assert body["reviewee_name"] == "alice"


def test_create_review_non_participant(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_trade(app, client, completed=True)
    token_carol, user_carol = register_user(client, "carol")
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 5},
        headers=auth_header(token_carol),
    )
    assert resp.status_code == 403


def test_create_review_trade_not_completed(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_trade(app, client, completed=False)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 5},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 409


def test_duplicate_review_rejected(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_trade(app, client, completed=True)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 5},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 201
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 4},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 409


def test_rating_out_of_range_rejected(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_trade(app, client, completed=True)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 6},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 422
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 0},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 422


def test_user_reviews_and_trust(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_trade(app, client, completed=True)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 5, "comment": "great"},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 201
    resp = client.get("/api/users/%d/reviews" % user_owner["id"])
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["total"] == 1
    assert body["data"][0]["rating"] == 5
    assert body["data"][0]["reviewer_name"] == "bob"
    resp = client.get("/api/users/%d/trust" % user_owner["id"])
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["user_id"] == user_owner["id"]
    assert body["avg_rating"] == 5.0
    assert body["review_count"] == 1
    resp = client.get("/api/users/%d/trust" % user_requester["id"])
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["avg_rating"] is None
    assert body["review_count"] == 0


def test_create_review_rating_not_integer(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_trade(app, client, completed=True)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": "5"},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 422
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 4.5},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 422


def test_create_review_trade_not_completed_does_not_save(
    app, client
):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_trade(app, client, completed=False)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 5},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 409
    resp = client.get("/api/users/%d/reviews" % user_owner["id"])
    assert resp.get_json()["total"] == 0


def test_create_review_self_rejected(app, client):
    token_a, user_a = register_user(client, "alice")
    add_category(app)
    item_id = create_item(client, token_a)
    request_id = create_request(client, token_a, item_id)
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(token_a),
    )
    assert resp.status_code == 200
    resp = client.get("/api/trades", headers=auth_header(token_a))
    trade_id = resp.get_json()["data"][0]["id"]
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
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 5},
        headers=auth_header(token_a),
    )
    assert resp.status_code == 400


def test_trust_average_with_multiple_reviews(app, client):
    token_a, user_a = register_user(client, "alice")
    token_b, user_b = register_user(client, "bob")
    add_category(app)
    trade_ids = []
    for _ in range(2):
        item_id = create_item(client, token_a)
        request_id = create_request(client, token_b, item_id)
        resp = client.post(
            "/api/requests/%d/respond" % request_id,
            json={"respond": "accept"},
            headers=auth_header(token_a),
        )
        assert resp.status_code == 200
        resp = client.get("/api/trades", headers=auth_header(token_a))
        trade_id = resp.get_json()["data"][0]["id"]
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
        trade_ids.append(trade_id)
    for trade_id, rating in zip(trade_ids, (5, 4)):
        resp = client.post(
            "/api/trades/%d/reviews" % trade_id,
            json={"rating": rating},
            headers=auth_header(token_b),
        )
        assert resp.status_code == 201
    resp = client.get("/api/users/%d/trust" % user_a["id"])
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["avg_rating"] == 4.5
    assert body["review_count"] == 2


def test_create_review_rating_non_integer(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_trade(app, client, completed=True)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": "five"},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 422
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 4.5},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 422


def test_create_review_trade_not_found(client):
    token, user = register_user(client, "alice")
    resp = client.post(
        "/api/trades/999999/reviews",
        json={"rating": 5},
        headers=auth_header(token),
    )
    assert resp.status_code == 404


def test_create_review_comment_must_be_string(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_trade(app, client, completed=True)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 5, "comment": 123},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 422
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 5, "comment": None},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 201


def test_owner_reviews_requester_uses_display_name(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_trade(app, client, completed=True)
    resp = client.patch(
        "/api/me",
        json={"display_name": "鲍勃"},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 200
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": 4},
        headers=auth_header(token_owner),
    )
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["reviewer_id"] == user_owner["id"]
    assert body["reviewee_id"] == user_requester["id"]
    assert body["reviewee_name"] == "鲍勃"


def test_create_review_bool_rating(app, client):
    token_owner, user_owner, token_requester, user_requester, trade_id = \
        setup_trade(app, client, completed=True)
    resp = client.post(
        "/api/trades/%d/reviews" % trade_id,
        json={"rating": True},
        headers=auth_header(token_requester),
    )
    assert resp.status_code == 422
