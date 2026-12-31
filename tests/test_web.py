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


def test_index_page_returns_200_and_lists_items(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    assert resp.status_code == 201
    list_resp = client.get("/")
    assert list_resp.status_code == 200
    assert b"Desk" in list_resp.data


def test_item_detail_page_returns_200(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    item_id = resp.get_json()["id"]
    detail_resp = client.get("/items/%d" % item_id)
    assert detail_resp.status_code == 200
    assert b"Desk" in detail_resp.data


def test_new_item_form_page_returns_200(client, web_login):
    register_user(client)
    web_login("alice")
    resp = client.get("/items/new")
    assert resp.status_code == 200


def test_login_page_returns_200(client):
    resp = client.get("/login")
    assert resp.status_code == 200


def test_register_page_returns_200(client):
    resp = client.get("/register")
    assert resp.status_code == 200


def test_requests_page_returns_200(client, web_login):
    register_user(client)
    web_login("alice")
    resp = client.get("/requests")
    assert resp.status_code == 200


def test_trades_page_returns_200(client, web_login):
    register_user(client)
    web_login("alice")
    resp = client.get("/trades")
    assert resp.status_code == 200


def test_post_new_item_creates_and_redirects(app, client, web_login):
    register_user(client)
    web_login("alice")
    add_category(app)
    resp = client.post(
        "/items/new",
        data={"name": "Lamp", "category": "books",
              "trade_method": "自提",
              "province": "浙江省", "city": "杭州市", "district": "西湖区"},
    )
    assert resp.status_code == 302
    location = resp.headers["Location"]
    assert location.startswith("/items/")
    follow_resp = client.get(location)
    assert follow_resp.status_code == 200
    assert b"Lamp" in follow_resp.data
