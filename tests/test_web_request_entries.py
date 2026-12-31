from unittest import mock

import app.web as web_module


def register_user(client, username):
    resp = client.post("/api/auth/register", json={
        "username": username,
        "email": username + "@example.com",
        "password": "secret123",
    })
    assert resp.status_code == 201
    return resp.get_json()["token"]


def auth_header(token):
    return {"Authorization": "Bearer " + token}


def add_category(app):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "INSERT INTO Category (name) VALUES ('数码')"
        )
        conn.commit()


def create_item(client, token):
    resp = client.post("/api/items", json={
        "name": "相机",
        "category": "数码",
        "trade_method": "自提",
        "images": [],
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


def setup_pending_request(app, client):
    token_seller = register_user(client, "seller")
    token_buyer = register_user(client, "buyer")
    add_category(app)
    item_id = create_item(client, token_seller)
    create_request(client, token_buyer, item_id)
    return token_seller, token_buyer, item_id


def test_request_entries_batched_item_lookup(app, client, web_login):
    setup_pending_request(app, client)
    log = []
    real_get_db = web_module.get_db

    class SpyConnection:
        def __init__(self, conn):
            self._conn = conn

        def execute(self, sql, *args, **kwargs):
            if "WHERE id = ?" in sql:
                log.append(sql)
            return self._conn.execute(sql, *args, **kwargs)

        def __getattr__(self, name):
            return getattr(self._conn, name)

    def fake_get_db():
        return SpyConnection(real_get_db())

    web_login("buyer")
    with mock.patch.object(web_module, "get_db", fake_get_db):
        resp = client.get("/requests")
    assert resp.status_code == 200
    assert all("WHERE id = ?" not in sql for sql in log)
