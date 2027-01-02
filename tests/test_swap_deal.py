import sqlite3

import pytest

import app.db as db_module
from app import create_app

LEGACY_SCHEMA = db_module.SCHEMA.replace(
    "    offered_item_id INTEGER,\n", ""
).replace(
    ",\n    FOREIGN KEY (offered_item_id) REFERENCES Item(id)", ""
)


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


def add_category(app, name="books"):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "INSERT INTO Category (name) VALUES (?)", (name,)
        )
        conn.commit()


def create_item(client, token, name):
    resp = client.post("/api/items", json={
        "name": name,
        "category": "books",
        "trade_method": "自提",
        "images": [],
        "province": "浙江省",
        "city": "杭州市",
        "district": "西湖区",
        "street": "文新街道",
    }, headers=auth_header(token))
    assert resp.status_code == 201
    return resp.get_json()["id"]


def post_request(client, token, target_item_id, **overrides):
    payload = {
        "target_item_id": target_item_id,
        "request_type": "交换",
        "trade_method": "自提",
    }
    payload.update(overrides)
    return client.post(
        "/api/requests", json=payload, headers=auth_header(token)
    )


def respond(client, token, request_id, action="accept"):
    return client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": action},
        headers=auth_header(token),
    )


def trade_for(client, token, request_id):
    resp = client.get("/api/trades", headers=auth_header(token))
    assert resp.status_code == 200
    for trade in resp.get_json()["data"]:
        if trade["request_id"] == request_id:
            return trade["id"]
    return None


def accept_and_complete(client, token, trade_id):
    resp = client.patch(
        "/api/trades/%d" % trade_id,
        json={"action": "accept"},
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    return client.post(
        "/api/trades/%d/complete" % trade_id,
        headers=auth_header(token),
    )


def item_status(app, item_id):
    with app.app_context():
        from app.db import get_db

        row = get_db().execute(
            "SELECT status FROM Item WHERE id = ?", (item_id,)
        ).fetchone()
    return row["status"]


def request_row(app, request_id):
    with app.app_context():
        from app.db import get_db

        return get_db().execute(
            "SELECT * FROM ExchangeRequest WHERE id = ?",
            (request_id,),
        ).fetchone()


def events(client, token):
    resp = client.get("/api/notifications", headers=auth_header(token))
    assert resp.status_code == 200
    return [n["event_type"] for n in resp.get_json()["data"]]


def visible(client, token, item_id):
    """The item shows up in the public list (active items only)."""
    resp = client.get("/api/items", headers=auth_header(token))
    assert resp.status_code == 200
    return any(
        item["id"] == item_id for item in resp.get_json()["data"]
    )


@pytest.fixture
def parties(app, client):
    """Seller with item A, buyer with item B, outsider with item C."""
    add_category(app)
    seller = register_user(client, "seller")
    buyer = register_user(client, "buyer")
    outsider = register_user(client, "outsider")
    return {
        "seller": seller,
        "buyer": buyer,
        "outsider": outsider,
        "a": create_item(client, seller, "A"),
        "b": create_item(client, buyer, "B"),
        "c": create_item(client, outsider, "C"),
    }


# --- 发起请求时的交换物校验（验收 5、6、9） ---


def test_swap_requires_offered_item(client, parties):
    resp = post_request(client, parties["buyer"], parties["a"])
    assert resp.status_code == 400


def test_deal_rejects_offered_item(client, parties):
    resp = post_request(
        client, parties["buyer"], parties["a"],
        request_type="成交", offered_item_id=parties["b"],
    )
    assert resp.status_code == 400


def test_offered_item_must_exist(client, parties):
    resp = post_request(
        client, parties["buyer"], parties["a"], offered_item_id=999
    )
    assert resp.status_code == 404


def test_offered_item_must_belong_to_requester(client, parties):
    resp = post_request(
        client, parties["buyer"], parties["a"],
        offered_item_id=parties["c"],
    )
    assert resp.status_code == 403


def test_offered_item_must_be_active(app, client, parties):
    resp = client.post(
        "/api/items/%d/archive" % parties["b"],
        headers=auth_header(parties["buyer"]),
    )
    assert resp.status_code == 200
    resp = post_request(
        client, parties["buyer"], parties["a"],
        offered_item_id=parties["b"],
    )
    assert resp.status_code == 409


def test_offered_item_must_differ_from_target(client, parties):
    resp = post_request(
        client, parties["buyer"], parties["a"],
        offered_item_id=parties["a"],
    )
    assert resp.status_code == 400


@pytest.mark.parametrize("value", ["2", 0, -1, True, 1.5])
def test_offered_item_id_must_be_positive_integer(
    client, parties, value
):
    resp = post_request(
        client, parties["buyer"], parties["a"],
        offered_item_id=value,
    )
    assert resp.status_code == 400


def test_swap_request_records_offered_item(client, parties):
    resp = post_request(
        client, parties["buyer"], parties["a"],
        offered_item_id=parties["b"],
    )
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["request_type"] == "交换"
    assert body["offered_item_id"] == parties["b"]
    assert body["status"] == "待处理"


def test_deal_request_has_no_offered_item(client, parties):
    resp = post_request(
        client, parties["buyer"], parties["a"], request_type="成交"
    )
    assert resp.status_code == 201
    assert resp.get_json()["offered_item_id"] is None


# --- 接受时复核（验收 7） ---


def test_accept_swap_rechecks_offered_item(app, client, parties):
    resp = post_request(
        client, parties["buyer"], parties["a"],
        offered_item_id=parties["b"],
    )
    request_id = resp.get_json()["id"]
    client.post(
        "/api/items/%d/archive" % parties["b"],
        headers=auth_header(parties["buyer"]),
    )
    resp = respond(client, parties["seller"], request_id)
    assert resp.status_code == 409
    assert request_row(app, request_id)["status"] == "待处理"
    assert trade_for(client, parties["seller"], request_id) is None


# --- 交易完成的效果（验收 5、6、7 of SRS 03） ---


def test_completing_swap_archives_items_and_cancels_other_requests(
    app, client, parties
):
    resp = post_request(
        client, parties["buyer"], parties["a"],
        offered_item_id=parties["b"],
    )
    swap_id = resp.get_json()["id"]
    # 其它待处理请求：目标物品是 A 的直接申领、以 B 为交换物的交换
    deal_id = post_request(
        client, parties["outsider"], parties["a"], request_type="成交"
    ).get_json()["id"]
    other_swap_id = post_request(
        client, parties["buyer"], parties["c"],
        offered_item_id=parties["b"],
    ).get_json()["id"]

    assert respond(
        client, parties["seller"], swap_id
    ).status_code == 200
    trade_id = trade_for(client, parties["seller"], swap_id)
    resp = accept_and_complete(client, parties["seller"], trade_id)
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "已完成"

    for item_id in (parties["a"], parties["b"]):
        assert item_status(app, item_id) == "已下架"
        assert not visible(client, parties["seller"], item_id)
    assert item_status(app, parties["c"]) == "正常"

    assert request_row(app, swap_id)["status"] == "已接受"
    assert request_row(app, deal_id)["status"] == "已取消"
    assert request_row(app, other_swap_id)["status"] == "已取消"
    assert "request_cancelled" in events(client, parties["outsider"])
    buyer_events = events(client, parties["buyer"])
    assert buyer_events.count("request_cancelled") == 1
    assert "trade_completed" in buyer_events


def test_completing_deal_archives_only_target_item(app, client, parties):
    deal_id = post_request(
        client, parties["buyer"], parties["a"], request_type="成交"
    ).get_json()["id"]
    assert respond(
        client, parties["seller"], deal_id
    ).status_code == 200
    trade_id = trade_for(client, parties["seller"], deal_id)
    assert accept_and_complete(
        client, parties["seller"], trade_id
    ).status_code == 200
    assert item_status(app, parties["a"]) == "已下架"
    assert item_status(app, parties["b"]) == "正常"
    assert visible(client, parties["buyer"], parties["b"])


def test_completion_fails_when_offered_item_gone_and_changes_nothing(
    app, client, parties
):
    swap_id = post_request(
        client, parties["buyer"], parties["a"],
        offered_item_id=parties["b"],
    ).get_json()["id"]
    deal_id = post_request(
        client, parties["outsider"], parties["a"], request_type="成交"
    ).get_json()["id"]
    assert respond(
        client, parties["seller"], swap_id
    ).status_code == 200
    trade_id = trade_for(client, parties["seller"], swap_id)
    resp = client.patch(
        "/api/trades/%d" % trade_id,
        json={"action": "accept"},
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 200
    client.post(
        "/api/items/%d/archive" % parties["b"],
        headers=auth_header(parties["buyer"]),
    )
    resp = client.post(
        "/api/trades/%d/complete" % trade_id,
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 409
    with app.app_context():
        from app.db import get_db

        trade = get_db().execute(
            "SELECT status, completed_at FROM Trade WHERE id = ?",
            (trade_id,),
        ).fetchone()
    assert trade["status"] == "已接受"
    assert trade["completed_at"] is None
    assert item_status(app, parties["a"]) == "正常"
    assert request_row(app, deal_id)["status"] == "待处理"


# --- 存量交换请求（验收 8） ---


def test_legacy_swap_without_offered_item_still_flows(app, client, parties):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "INSERT INTO ExchangeRequest (from_user_id, target_item_id,"
            " request_type, trade_method, status)"
            " VALUES (?, ?, '交换', '自提', '待处理')",
            (parties["outsider"], parties["a"]),
        )
        conn.commit()
        legacy_id = conn.execute(
            "SELECT MAX(id) AS id FROM ExchangeRequest"
        ).fetchone()["id"]
    assert request_row(app, legacy_id)["offered_item_id"] is None
    assert respond(
        client, parties["seller"], legacy_id
    ).status_code == 200
    trade_id = trade_for(client, parties["seller"], legacy_id)
    assert accept_and_complete(
        client, parties["seller"], trade_id
    ).status_code == 200
    assert item_status(app, parties["a"]) == "已下架"
    assert item_status(app, parties["c"]) == "正常"


def test_legacy_database_gets_offered_item_column(tmp_path):
    db_path = str(tmp_path / "legacy.db")
    conn = sqlite3.connect(db_path)
    conn.executescript(LEGACY_SCHEMA)
    conn.commit()
    conn.close()
    app = create_app({
        "DATABASE": db_path,
        "TESTING": True,
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
    })
    with app.app_context():
        from app.db import get_db

        names = {
            row[1] for row in get_db().execute(
                "PRAGMA table_info(ExchangeRequest)"
            )
        }
    assert "offered_item_id" in names


# --- 页面展示与表单 ---


def test_item_detail_form_lists_my_items(client, web_login, parties):
    body = client.get("/items/%d" % parties["a"]).get_data(as_text=True)
    assert "登录" in body
    assert 'name="offered_item_id"' not in body
    web_login("buyer")
    body = client.get("/items/%d" % parties["a"]).get_data(as_text=True)
    assert 'name="offered_item_id"' in body
    assert '<option value="%d">B</option>' % parties["b"] in body
    assert ">A</option>" not in body
    assert ">C</option>" not in body


def test_web_swap_request_uses_offered_item(app, client, web_login, parties):
    web_login("buyer")
    resp = client.post(
        "/items/%d/request" % parties["a"],
        data={
            "request_type": "交换",
            "trade_method": "线下交换",
            "offered_item_id": str(parties["b"]),
        },
    )
    assert resp.status_code == 302
    listing = client.get(
        "/api/requests", headers=auth_header(parties["buyer"])
    )
    assert listing.get_json()["data"][0]["offered_item_id"] == (
        parties["b"]
    )


def test_web_swap_without_offered_item_shows_error(
    client, web_login, parties
):
    web_login("buyer")
    resp = client.post(
        "/items/%d/request" % parties["a"],
        data={"request_type": "交换", "trade_method": "自提"},
    )
    assert resp.status_code == 200
    assert "offered_item_id is required" in resp.get_data(as_text=True)
    listing = client.get(
        "/api/requests", headers=auth_header(parties["buyer"])
    )
    assert listing.get_json()["total"] == 0


def test_requests_page_labels(client, web_login, parties):
    post_request(
        client, parties["buyer"], parties["a"],
        offered_item_id=parties["b"],
    )
    post_request(
        client, parties["outsider"], parties["a"], request_type="成交"
    )
    web_login("seller")
    body = client.get("/requests").get_data(as_text=True)
    assert "交换（用「B」）" in body
    assert "直接申领" in body
    assert "未指定交换物" not in body


def test_requests_page_labels_legacy_swap(app, client, web_login, parties):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "INSERT INTO ExchangeRequest (from_user_id, target_item_id,"
            " request_type, trade_method, status)"
            " VALUES (?, ?, '交换', '自提', '待处理')",
            (parties["buyer"], parties["a"]),
        )
        conn.commit()
    web_login("seller")
    body = client.get("/requests").get_data(as_text=True)
    assert "交换（未指定交换物）" in body


def test_trade_detail_shows_offered_item(client, web_login, parties):
    swap_id = post_request(
        client, parties["buyer"], parties["a"],
        offered_item_id=parties["b"],
    ).get_json()["id"]
    respond(client, parties["seller"], swap_id)
    trade_id = trade_for(client, parties["seller"], swap_id)
    web_login("buyer")
    body = client.get(
        "/trades/%d" % trade_id
    ).get_data(as_text=True)
    assert "请求类型：交换" in body
    assert "交换物：B" in body
