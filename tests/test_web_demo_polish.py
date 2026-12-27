import os

import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    db_path = tmp_path / "test.db"
    app = create_app({
        "DATABASE": str(db_path),
        "TESTING": True,
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
    })
    yield app


@pytest.fixture
def client(app):
    return app.test_client()


def _register(client, username="alice"):
    resp = client.post("/api/auth/register", json={
        "username": username,
        "email": username + "@example.com",
        "password": "secret123",
    })
    assert resp.status_code == 201
    return resp.get_json()["token"]


def _auth(token):
    return {"Authorization": "Bearer " + token}


def _add_category(app, name="books"):
    with app.app_context():
        from app.db import get_db
        conn = get_db()
        conn.execute("INSERT INTO Category (name) VALUES (?)", (name,))
        conn.commit()


def _create_item(client, token, name="Desk"):
    return client.post("/api/items", json={
        "name": name,
        "category": "books",
        "trade_method": "自提",
        "images": [{"url": "http://example.com/desk.jpg"}],
    }, headers=_auth(token))


def _login_page(client, username="alice", password="secret123"):
    token = _register(client, username)
    resp = client.post(
        "/login",
        data={"username": username, "password": password},
    )
    assert resp.status_code == 302
    return token


# AC-1: 首页卡片布局：有物品时包含 item-card、图片与物品名称。
def test_index_renders_item_cards(app, client):
    _add_category(app)
    token = _register(client)
    _create_item(client, token, "北欧风床头灯")
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"item-card" in resp.data
    assert b"<img" in resp.data
    assert "北欧风床头灯".encode() in resp.data


# AC-2: 首页无物品时显示友好空状态。
def test_index_empty_state(app, client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "暂无物品".encode() in resp.data


# AC-3: 登录后且存在未读通知，导航栏显示未读数。
def test_nav_shows_unread_count(app, client):
    _login_page(client)
    with app.app_context():
        from app.db import get_db
        conn = get_db()
        user = conn.execute(
            "SELECT id FROM \"User\" WHERE username = 'alice'"
        ).fetchone()
        conn.execute(
            "INSERT INTO Notification"
            " (recipient_id, actor_id, event_type, content,"
            " related_type, related_id, is_read)"
            " VALUES (?, ?, 'message', '你好', 'request', 1, 0)",
            (user["id"], user["id"]),
        )
        conn.commit()
    resp = client.get("/")
    assert resp.status_code == 200
    assert b'class="nav-badge"' in resp.data
    assert b"1" in resp.data


# AC-4: 我的物品页每件正常物品呈现编辑/下架/删除按钮。
def test_my_items_shows_action_buttons(app, client):
    token = _login_page(client)
    _add_category(app)
    _create_item(client, token, "折叠办公椅")
    resp = client.get("/items/mine")
    assert resp.status_code == 200
    assert "折叠办公椅".encode() in resp.data
    assert "编辑".encode() in resp.data
    assert "下架".encode() in resp.data
    assert "删除".encode() in resp.data


# AC-5: 样式文件包含卡片网格与按钮选择器。
def test_style_css_has_card_and_button():
    here = os.path.dirname(__file__)
    css_path = os.path.join(here, "..", "static", "style.css")
    with open(css_path, encoding="utf-8") as fh:
        css = fh.read()
    assert "item-card" in css
    assert ".btn" in css


# AC-6: 物品详情页包含物品图片 img 标签。
def test_item_detail_shows_image(app, client):
    _add_category(app)
    token = _register(client)
    resp = _create_item(client, token, "人类简史")
    item_id = resp.get_json()["id"]
    resp = client.get("/items/%d" % item_id)
    assert resp.status_code == 200
    assert b"<img" in resp.data
    assert "人类简史".encode() in resp.data
