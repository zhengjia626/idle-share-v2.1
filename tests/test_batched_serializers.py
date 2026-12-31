from unittest import mock

import app.me as me_module
import app.reviews as reviews_module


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


def create_item(client, token, name):
    resp = client.post("/api/items", json={
        "name": name,
        "category": "数码",
        "trade_method": "自提",
        "images": [],
        "province": "浙江省",
        "city": "杭州市",
        "district": "西湖区",
        "street": "文新街道",
    }, headers=auth_header(token))
    assert resp.status_code == 201


def test_me_summary_has_no_per_row_item_queries(app, client):
    token = register_user(client, "alice")
    add_category(app)
    create_item(client, token, "相机")
    create_item(client, token, "手机")
    log = []
    real_get_db = me_module.get_db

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

    with mock.patch.object(me_module, "get_db", fake_get_db):
        resp = client.get("/api/me/summary", headers=auth_header(token))
    assert resp.status_code == 200
    assert all("WHERE id = ?" not in sql for sql in log)


def test_user_reviews_batched_display_names(app, client):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "INSERT INTO User (username, email, password, display_name)"
            " VALUES ('reviewee', 'reviewee@x.com', 'x', NULL)"
        )
        conn.execute(
            "INSERT INTO User (username, email, password, display_name)"
            " VALUES ('rev2', 'rev2@x.com', 'x', 'Bob')"
        )
        conn.execute(
            "INSERT INTO User (username, email, password, display_name)"
            " VALUES ('rev3', 'rev3@x.com', 'x', NULL)"
        )
        for reviewer in (2, 3):
            conn.execute(
                "INSERT INTO Review (trade_id, reviewer_id, reviewee_id,"
                " rating) VALUES (1, ?, 1, 5)",
                (reviewer,),
            )
        conn.commit()
    log = []
    real_get_db = reviews_module.get_db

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

    with mock.patch.object(reviews_module, "get_db", fake_get_db):
        resp = client.get("/api/users/1/reviews")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["total"] == 2
    names = {r["reviewer_name"] for r in data["data"]}
    assert names == {"Bob", "rev3"}
    assert all("WHERE id = ?" not in sql for sql in log)
