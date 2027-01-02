import io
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
        "province": "浙江省", "city": "杭州市", "district": "西湖区", "street": "文新街道",
    }, headers=_auth(token))


def _signin(client, username="alice", password="secret123"):
    resp = client.post(
        "/login",
        data={"username": username, "password": password},
    )
    assert resp.status_code == 302


def _login_page(client, username="alice", password="secret123"):
    token = _register(client, username)
    _signin(client, username, password)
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


# AC-7: 物品拥有者可上传图片，详情页展示新图；非拥有者上传返回 403。
def test_item_owner_can_upload_image(app, client):
    _add_category(app)
    token = _login_page(client)
    resp = _create_item(client, token, "可上传图的物品")
    assert resp.status_code == 201
    item_id = resp.get_json()["id"]
    image = (io.BytesIO(b"\x89PNG\r\n\x1a\nfake-payload"), "photo.png")
    resp = client.post(
        "/items/%d/images" % item_id,
        data={"image": image},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/items/%d" % item_id)
    resp = client.get("/items/%d" % item_id)
    assert resp.status_code == 200
    assert b"/uploads/" in resp.data

    # 非拥有者上传同一物品 → 403
    _register(client, "bob")
    _signin(client, "bob")
    image2 = (io.BytesIO(b"\x89PNG\r\n\x1a\nfake-payload"), "photo.png")
    resp = client.post(
        "/items/%d/images" % item_id,
        data={"image": image2},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 403


# AC-8: 通知/请求/交易/个人中心页渲染无误且包含关键信息。
def test_table_pages_render(app, client):
    _login_page(client)
    cases = [
        ("/notifications", "消息通知".encode()),
        ("/requests", "请求列表".encode()),
        ("/trades", "交易/订单列表".encode()),
        ("/me", "个人中心".encode()),
    ]
    for path, needle in cases:
        resp = client.get(path)
        assert resp.status_code == 200, path
        assert needle in resp.data, path


# AC-9: 协商对话页按发送方左右分置消息气泡：自己发言靠右、对方发言靠左，
# 每条含发送者与时间。
def test_message_bubbles(app, client):
    alice_token = _login_page(client, "alice")  # Cookie -> alice
    _add_category(app)
    resp = _create_item(client, alice_token, "测试物品")
    assert resp.status_code == 201
    item_id = resp.get_json()["id"]

    bob_token = _register(client, "bob")
    _signin(client, "bob")  # Cookie -> bob
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": item_id,
            "request_type": "成交",
            "trade_method": "自提",
        },
        headers=_auth(bob_token),
    )
    assert resp.status_code == 201, resp.get_data(as_text=True)
    request_id = resp.get_json()["id"]

    # alice 作为卖家/发布方发言
    _signin(client, "alice")  # Cookie -> alice
    client.post(
        "/api/requests/%d/messages" % request_id,
        json={"content": "你好，我是卖家"},
        headers=_auth(alice_token),
    )
    # bob 作为买家/请求方发言
    _signin(client, "bob")  # Cookie -> bob
    client.post(
        "/api/requests/%d/messages" % request_id,
        json={"content": "你好，我是买家"},
        headers=_auth(bob_token),
    )

    # alice 再次查看对话页：自己发言应为 message-own，对方为 message-other
    _signin(client, "alice")  # Cookie -> alice
    resp = client.get("/requests/%d/messages" % request_id)
    assert resp.status_code == 200
    assert b"message-own" in resp.data
    assert b"message-other" in resp.data
    assert "我".encode() in resp.data
    assert b"bob" in resp.data


# AC-10: 登录/注册页：含用户名/密码/邮箱输入框与提交按钮。
def test_auth_pages_render(app, client):
    cases = [
        ("/login", ["登录", "用户名", "密码"]),
        ("/register", ["注册", "用户名", "邮箱", "密码"]),
    ]
    for path, needles in cases:
        resp = client.get(path)
        assert resp.status_code == 200, path
        for needle in needles:
            assert needle.encode() in resp.data, (path, needle)


# AC-11: 发布/编辑物品页：含名称、分类、期望成交方式字段与提交按钮。
def test_item_form_pages_render(app, client):
    _login_page(client)
    _add_category(app)
    resp = client.get("/items/new")
    assert resp.status_code == 200
    assert "发布闲置物品".encode() in resp.data
    assert "分类".encode() in resp.data
    assert "期望成交方式".encode() in resp.data
    assert "发布".encode() in resp.data

    # 编辑页：物品拥有者可在编辑页看到原有值与“保存”按钮
    bob_token = _register(client, "bob")
    _signin(client, "bob")
    resp = _create_item(client, bob_token, "可编辑的书桌")
    assert resp.status_code == 201
    item_id = resp.get_json()["id"]
    resp = client.get("/items/%d/edit" % item_id)
    assert resp.status_code == 200
    assert "编辑物品".encode() in resp.data
    assert "可编辑的书桌".encode() in resp.data
    assert "保存".encode() in resp.data


# AC-12: 交易详情页：状态徽章与交易双方信息。
def test_trade_detail_shows_status_and_parties(app, client):
    alice_token = _login_page(client)  # alice 为卖家，Cookie 已为 alice
    _add_category(app)
    resp = _create_item(client, alice_token, "二手书架")
    assert resp.status_code == 201
    item_id = resp.get_json()["id"]

    bob_token = _register(client, "bob")
    _signin(client, "bob")  # Cookie 切到 bob
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": item_id,
            "request_type": "成交",
            "trade_method": "自提",
        },
        headers=_auth(bob_token),
    )
    assert resp.status_code == 201
    request_id = resp.get_json()["id"]

    _signin(client, "alice")  # Cookie 切回 alice
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=_auth(alice_token),
    )
    assert resp.status_code == 200
    trades = client.get(
        "/api/trades", headers=_auth(alice_token)
    )
    trade_id = [
        t["id"] for t in trades.get_json()["data"]
        if t["request_id"] == request_id
    ][0]

    resp = client.get("/trades/%d" % trade_id)
    assert resp.status_code == 200
    assert b"status-badge" in resp.data
    assert "alice".encode() in resp.data
    assert "bob".encode() in resp.data
    assert "二手书架".encode() in resp.data


# AC-13: 页面路由抛出 APIError 时渲染 error.html，含错误提示与“返回首页”链接。
def test_page_error_renders_error_page(app, client):
    alice_token = _login_page(client)
    _add_category(app)
    resp = _create_item(client, alice_token, "目标物品")
    assert resp.status_code == 201
    item_id = resp.get_json()["id"]

    _register(client, "bob")
    _signin(client, "bob")
    resp = client.post(
        "/items/%d/request" % item_id,
        data={"request_type": "无此类型", "trade_method": "自提"},
    )
    assert resp.status_code == 400
    assert "出错了".encode() in resp.data
    assert b'href="/"' in resp.data


# 样式文件包含新增表单页与交易详情的选择器。
def test_style_css_has_form_and_trade_selectors():
    here = os.path.dirname(__file__)
    css_path = os.path.join(here, "..", "static", "style.css")
    with open(css_path, encoding="utf-8") as fh:
        css = fh.read()
    assert "auth-card" in css
    assert "form-card" in css
    assert "trade-card" in css


# 错误页样式包含 .error-page 容器与 .btn-lg 按钮。
def test_style_css_has_error_page_selectors():
    here = os.path.dirname(__file__)
    css_path = os.path.join(here, "..", "static", "style.css")
    with open(css_path, encoding="utf-8") as fh:
        css = fh.read()
    assert ".error-page" in css
    assert ".btn-lg" in css
