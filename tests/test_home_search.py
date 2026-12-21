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


def add_category(app, name):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "INSERT INTO Category (name) VALUES (?)", (name,)
        )
        conn.commit()


def create_item(client, token, name, category):
    resp = client.post("/api/items", json={
        "name": name,
        "category": category,
        "trade_method": "自提",
        "images": [],
    }, headers=auth_header(token))
    assert resp.status_code == 201
    return resp.get_json()["id"]


def setup_items(app, client):
    token = register_user(client)
    add_category(app, "数码")
    add_category(app, "书籍")
    create_item(client, token, "相机", "数码")
    create_item(client, token, "手机", "数码")
    create_item(client, token, "笔记本", "书籍")


def test_keyword_search(app, client):
    setup_items(app, client)
    resp = client.get("/?q=相机")
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "相机" in data
    assert "手机" not in data
    assert "笔记本" not in data


def test_category_filter(app, client):
    setup_items(app, client)
    resp = client.get("/?category=数码")
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "相机" in data
    assert "手机" in data
    assert "笔记本" not in data


def test_combined_filter(app, client):
    setup_items(app, client)
    resp = client.get("/?q=相机&category=数码")
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "相机" in data
    assert "手机" not in data
    assert "笔记本" not in data


def test_no_results(app, client):
    setup_items(app, client)
    resp = client.get("/?q=不存在的词")
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "暂无匹配物品" in data
