from unittest import mock

import app.web as web_module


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
        "province": "浙江省",
        "city": "杭州市",
        "district": "西湖区",
        "street": "文新街道",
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


def create_item_with_region(client, token, name, category, region):
    resp = client.post("/api/items", json={
        "name": name,
        "category": category,
        "trade_method": "自提",
        "region": region,
        "images": [],
        "province": "浙江省",
        "city": "杭州市",
        "district": "西湖区",
        "street": "文新街道",
    }, headers=auth_header(token))
    assert resp.status_code == 201
    return resp.get_json()["id"]


def test_region_filter(app, client):
    token = register_user(client)
    add_category(app, "数码")
    create_item_with_region(client, token, "相机", "数码", "北京")
    create_item_with_region(client, token, "手机", "数码", "上海")
    resp = client.get("/?region=北京")
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "相机" in data
    assert "手机" not in data


def test_default_other_category_exists(app, client):
    with app.app_context():
        from app.db import get_db
        row = get_db().execute(
            "SELECT id FROM Category WHERE name = ?", ("其他",)
        ).fetchone()
        assert row is not None


def test_no_results(app, client):
    setup_items(app, client)
    resp = client.get("/?q=不存在的词")
    assert resp.status_code == 200
    data = resp.data.decode()
    assert "暂无匹配物品" in data


def test_home_has_no_per_item_category_queries(app, client):
    setup_items(app, client)
    log = []
    real_get_db = web_module.get_db

    class SpyConnection:
        def __init__(self, conn):
            self._conn = conn

        def execute(self, sql, *args, **kwargs):
            if "FROM Category" in sql:
                log.append(sql)
            return self._conn.execute(sql, *args, **kwargs)

        def __getattr__(self, name):
            return getattr(self._conn, name)

    def fake_get_db():
        return SpyConnection(real_get_db())

    with mock.patch.object(web_module, "get_db", fake_get_db):
        resp = client.get("/")
    assert resp.status_code == 200
    # No per-row category lookups; only batched queries are allowed.
    assert all("WHERE id = ?" not in sql for sql in log)
    assert len(log) >= 1
