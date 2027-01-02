import re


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


def create_items(client, token, count, category="数码"):
    for i in range(1, count + 1):
        resp = client.post("/api/items", json={
            "name": "item-%02d" % i,
            "category": category,
            "trade_method": "自提",
            "images": [],
            "province": "浙江省",
            "city": "杭州市",
            "district": "西湖区",
            "street": "文新街道",
        }, headers=auth_header(token))
        assert resp.status_code == 201


def setup(app, client, count=25):
    token = register_user(client)
    add_category(app, "数码")
    create_items(client, token, count)


def count_item_links(data):
    return len(re.findall(r'href="/items/\d+"', data))


def test_home_default_pagination_is_20(app, client):
    setup(app, client)
    resp = client.get("/")
    assert resp.status_code == 200
    data = resp.data.decode()
    assert count_item_links(data) == 20


def test_home_page_param_selects_page(app, client):
    setup(app, client)
    resp = client.get("/?page=2")
    assert resp.status_code == 200
    data = resp.data.decode()
    assert count_item_links(data) == 5
    assert "item-01" in data
    assert "item-06" not in data


def test_home_per_page_override(app, client):
    setup(app, client)
    resp = client.get("/?per_page=5")
    assert resp.status_code == 200
    data = resp.data.decode()
    assert count_item_links(data) == 5
    assert "item-25" in data
    assert "item-20" not in data


def test_home_pagination_invalid_params(app, client):
    setup(app, client)
    assert client.get("/?page=0").status_code == 400
    assert client.get("/?page=abc").status_code == 400
    assert client.get("/?per_page=101").status_code == 400


def test_home_pagination_preserves_filter(app, client):
    setup(app, client)
    resp = client.get("/?category=数码")
    assert resp.status_code == 200
    data = resp.data.decode()
    assert count_item_links(data) == 20
    # Pagination links keep the category filter.
    assert 'href="/?category=' in data
