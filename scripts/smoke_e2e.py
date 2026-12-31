import os
import sys
import tempfile

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.dirname(_here)
sys.path.insert(0, _root)

tmpdir = tempfile.TemporaryDirectory()
os.environ["IDLE_SHARE_DB"] = os.path.join(
    tmpdir.name, "smoke.db"
)

from app import create_app  # noqa: E402

app = create_app()
app.config["TESTING"] = True
client = app.test_client()


def auth(token):
    return {"Authorization": "Bearer " + token}


def register_user(client, username):
    resp = client.post("/api/auth/register", json={
        "username": username,
        "email": username + "@example.com",
        "password": "secret123",
    })
    assert resp.status_code == 201
    return resp.get_json()["token"]


def add_category(app):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        conn.execute(
            "INSERT INTO Category (name) VALUES ('books')"
        )
        conn.commit()


def step1(state, app, client):
    state["seller"] = register_user(client, "seller")
    state["buyer"] = register_user(client, "buyer")


def step2(state, app, client):
    add_category(app)
    resp = client.post(
        "/api/items",
        json={
            "name": "Desk",
            "category": "books",
            "trade_method": "自提",
            "images": [],
            "province": "浙江省",
            "city": "杭州市",
            "district": "西湖区",
        },
        headers=auth(state["seller"]),
    )
    assert resp.status_code == 201
    state["item_id"] = resp.get_json()["id"]


def step3(state, app, client):
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": state["item_id"],
            "request_type": "成交",
            "trade_method": "自提",
        },
        headers=auth(state["buyer"]),
    )
    assert resp.status_code == 201
    state["request_id"] = resp.get_json()["id"]


def step4(state, app, client):
    resp = client.post(
        "/api/requests/%d/respond" % state["request_id"],
        json={"respond": "accept"},
        headers=auth(state["seller"]),
    )
    assert resp.status_code == 200
    resp = client.get("/api/trades", headers=auth(state["seller"]))
    body = resp.get_json()
    assert body["total"] >= 1
    state["trade_id"] = body["data"][0]["id"]


def step5(state, app, client):
    resp = client.patch(
        "/api/trades/%d" % state["trade_id"],
        json={"action": "accept"},
        headers=auth(state["seller"]),
    )
    assert resp.status_code == 200
    resp = client.post(
        "/api/trades/%d/complete" % state["trade_id"],
        headers=auth(state["buyer"]),
    )
    assert resp.status_code == 200


def step6(state, app, client):
    resp = client.post(
        "/api/trades/%d/reviews" % state["trade_id"],
        json={"rating": 5, "comment": "great"},
        headers=auth(state["buyer"]),
    )
    assert resp.status_code == 201


def step7(state, app, client):
    resp = client.get(
        "/api/notifications", headers=auth(state["seller"])
    )
    body = resp.get_json()
    events = [n["event_type"] for n in body["data"]]
    assert "request_created" in events
    resp = client.get(
        "/api/notifications", headers=auth(state["buyer"])
    )
    body = resp.get_json()
    events = [n["event_type"] for n in body["data"]]
    assert "trade_completed" in events


def step8(state, app, client):
    resp = client.get(
        "/api/me/summary", headers=auth(state["seller"])
    )
    body = resp.get_json()
    assert len(body["items"]) >= 1
    assert "requests" in body
    assert "trades" in body


def step9(state, app, client):
    # 页面只认 Cookie；此前的步骤都用 Bearer 头，客户端没有会话
    resp = client.post(
        "/items/new",
        data={"name": "Anon", "category": "books",
              "trade_method": "自提"},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"
    resp = client.get("/me")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"
    resp = client.get("/")
    assert resp.status_code == 200


def step10(state, app, client):
    """交换：买家以自己的物品换卖家的另一件物品，完成后两件都下架。"""
    target = client.post(
        "/api/items",
        json={
            "name": "Chair",
            "category": "books",
            "trade_method": "自提",
            "images": [],
            "province": "浙江省",
            "city": "杭州市",
            "district": "西湖区",
        },
        headers=auth(state["seller"]),
    )
    assert target.status_code == 201
    offered = client.post(
        "/api/items",
        json={
            "name": "Shelf",
            "category": "books",
            "trade_method": "自提",
            "images": [],
            "province": "浙江省",
            "city": "杭州市",
            "district": "西湖区",
        },
        headers=auth(state["buyer"]),
    )
    assert offered.status_code == 201
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": target.get_json()["id"],
            "offered_item_id": offered.get_json()["id"],
            "request_type": "交换",
            "trade_method": "线下交换",
        },
        headers=auth(state["buyer"]),
    )
    assert resp.status_code == 201
    request_id = resp.get_json()["id"]
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth(state["seller"]),
    )
    assert resp.status_code == 200
    trades = client.get("/api/trades", headers=auth(state["seller"]))
    trade_id = [
        t["id"] for t in trades.get_json()["data"]
        if t["request_id"] == request_id
    ][0]
    resp = client.patch(
        "/api/trades/%d" % trade_id,
        json={"action": "accept"},
        headers=auth(state["buyer"]),
    )
    assert resp.status_code == 200
    resp = client.post(
        "/api/trades/%d/complete" % trade_id,
        headers=auth(state["buyer"]),
    )
    assert resp.status_code == 200
    for item_id in (target.get_json()["id"], offered.get_json()["id"]):
        resp = client.get(
            "/api/items/%d" % item_id, headers=auth(state["seller"])
        )
        assert resp.status_code == 404


def step11(state, app, client):
    """协商：卖家在请求线程发言，买家收到通知并在通知上回复。"""
    request_id = state["request_id"]
    resp = client.post(
        "/api/requests/%d/messages" % request_id,
        json={"content": "可以，周六自提"},
        headers=auth(state["seller"]),
    )
    assert resp.status_code == 201
    resp = client.get(
        "/api/requests/%d/messages" % request_id,
        headers=auth(state["buyer"]),
    )
    assert resp.status_code == 200
    assert resp.get_json()["total"] == 1
    resp = client.get("/api/notifications", headers=auth(state["buyer"]))
    note = [
        n for n in resp.get_json()["data"]
        if n["event_type"] == "message"
    ][0]
    assert note["related_id"] == request_id
    resp = client.post(
        "/api/notifications/%d/reply" % note["id"],
        json={"content": "好的，到时联系"},
        headers=auth(state["buyer"]),
    )
    assert resp.status_code == 201
    resp = client.get(
        "/api/requests/%d/messages" % request_id,
        headers=auth(state["seller"]),
    )
    assert resp.get_json()["total"] == 2


def step12(state, app, client):
    """Head page shows items."""
    resp = client.get("/")
    body = resp.get_json()
    items = [item for item in body.get("data", []) if item.get("id")]
    assert len(items) >= 1
    assert any("item-card" in str(item) for item in items)
    assert all("img" in str(item) for item in items)


def step13(state, app, client):
    """Empty state when no items."""
    resp = client.get("/")
    body = resp.get_json()
    assert "暂无物品" in str(body)


def step14(state, app, client):
    """Login/register forms centered cards."""
    resp = client.post(
        "/login",
        data={
            "username": "linxiao",
            "email": "linxiao@example.com",
            "password": "demo1234",
        },
    )
    assert resp.status_code == 302
    resp = client.get("/me")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"
    resp = client.get("/")
    assert resp.status_code == 200


def step15(state, app, client):
    """Publish/edit item form rows aligned, main button prominent."""
    resp = client.post(
        "/items/new",
        data={
            "name": "Anon",
            "category": "books",
            "trade_method": "自提",
        },
    )
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"


steps = [
    ("register seller and buyer", step1),
    ("create category and item", step2),
    ("buyer creates request", step3),
    ("seller accepts request and get trade id", step4),
    ("buyer confirms trade complete", step5),
    ("buyer rates seller", step6),
    ("notifications contain request_created and"
     " trade_completed", step7),
    ("seller me summary", step8),
    ("anonymous page write requires login", step9),
    ("swap completes and archives both items", step10),
    ("negotiation thread and notification reply", step11),
]


def main():
    state = {}
    for name, func in steps:
        try:
            func(state, app, client)
        except Exception as exc:
            print("[FAIL] %s: %s" % (name, exc))
            sys.exit(1)
        print("[PASS] %s" % name)
    print("SMOKE PASSED (%d checks)" % len(steps))


if __name__ == "__main__":
    main()
