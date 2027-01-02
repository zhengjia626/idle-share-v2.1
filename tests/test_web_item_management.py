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


def create_item(client, token):
    resp = client.post("/api/items", json={
        "name": "Desk",
        "category": "books",
        "trade_method": "自提",
        "province": "浙江省",
        "city": "杭州市",
        "district": "西湖区",
        "street": "文新街道",
    }, headers=auth_header(token))
    assert resp.status_code == 201
    return resp.get_json()["id"]


def test_my_items_page_lists_only_own_items(app, client, web_login):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    web_login("alice")
    resp = client.get("/items/mine")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Desk" in body
    assert "/items/%d/edit" % item_id in body
    register_user(client, "bob")
    web_login("bob")
    resp = client.get("/items/mine")
    assert resp.status_code == 200
    assert "Desk" not in resp.get_data(as_text=True)


def test_edit_item_page_shows_form(app, client, web_login):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    web_login("alice")
    resp = client.get("/items/%d/edit" % item_id)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert 'value="Desk"' in body
    assert 'action="/items/%d/edit"' % item_id in body


def test_edit_item_by_non_owner_shows_error(app, client, web_login):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    register_user(client, "bob")
    web_login("bob")
    resp = client.get("/items/%d/edit" % item_id)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Not the item owner" in body


def test_edit_item_page_via_post_updates_name(app, client, web_login):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    web_login("alice")
    resp = client.post(
        "/items/%d/edit" % item_id,
        data={
            "name": "New Desk",
            "category": "books",
            "trade_method": "自提",
            "description": "updated",
        },
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/items/%d" % item_id)
    resp = client.get("/items/%d" % item_id)
    assert "New Desk" in resp.get_data(as_text=True)


def test_edit_item_page_via_post_invalid_category_shows_error(
    app, client, web_login
):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    web_login("alice")
    resp = client.post(
        "/items/%d/edit" % item_id,
        data={
            "name": "X",
            "category": "missing",
            "trade_method": "自提",
        },
    )
    assert resp.status_code == 200
    assert "Category not found" in resp.get_data(as_text=True)


def test_archive_item_via_web(app, client, web_login):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    web_login("alice")
    resp = client.post("/items/%d/archive" % item_id)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/items/mine")
    resp = client.get("/items/mine")
    body = resp.get_data(as_text=True)
    assert "Desk" in body
    assert "已下架" in body
    assert 'href="/items/%d/edit"' % item_id not in body
    resp = client.get("/items/%d" % item_id)
    assert resp.status_code == 404
    resp = client.get("/items/%d/edit" % item_id)
    assert "Only active items can be edited" in resp.get_data(as_text=True)


def test_archive_item_twice_shows_error(app, client, web_login):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    web_login("alice")
    client.post("/items/%d/archive" % item_id)
    resp = client.post("/items/%d/archive" % item_id)
    assert resp.status_code == 200
    assert "Only active items can be archived" in resp.get_data(as_text=True)


def test_delete_item_via_web(app, client, web_login):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    web_login("alice")
    resp = client.post("/items/%d/delete" % item_id)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/items/mine")
    resp = client.get("/items/mine")
    assert "Desk" not in resp.get_data(as_text=True)
    resp = client.get("/api/items/%d" % item_id, headers=auth_header(token))
    assert resp.status_code == 404


def test_archive_by_non_owner_shows_error(app, client, web_login):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token)
    register_user(client, "bob")
    web_login("bob")
    resp = client.post("/items/%d/archive" % item_id)
    assert resp.status_code == 200
    assert "Not the item owner" in resp.get_data(as_text=True)
    resp = client.get("/items/mine")
    assert "Desk" not in resp.get_data(as_text=True)
