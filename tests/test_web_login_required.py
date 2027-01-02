import pytest

TABLES = (
    "Item", "ExchangeRequest", "Trade", "Notification", "Review",
)

PRIVATE_PAGES = [
    "/me",
    "/items/new",
    "/items/mine",
    "/requests",
    "/requests/1/messages",
    "/trades",
    "/trades/1",
    "/notifications",
]

WRITE_ROUTES = [
    ("/items/new", {
        "name": "Lamp", "category": "books", "trade_method": "自提",
        "province": "浙江省", "city": "杭州市", "district": "西湖区", "street": "文新街道",
    }),
    ("/items/1/edit", {
        "name": "X", "category": "books", "trade_method": "自提",
        "province": "浙江省", "city": "杭州市", "district": "西湖区", "street": "文新街道",
    }),
    ("/items/1/archive", {}),
    ("/items/1/delete", {}),
    ("/items/1/request", {
        "request_type": "交换", "trade_method": "自提",
    }),
    ("/requests/1/respond", {"respond": "accept"}),
    ("/requests/1/cancel", {}),
    ("/requests/1/messages", {"content": "hi"}),
    ("/trades/1/complete", {}),
    ("/trades/1/cancel", {}),
    ("/trades/1/review", {"rating": "5"}),
    ("/notifications/1/read", {}),
    ("/notifications/1/reply", {"content": "hi"}),
    ("/me", {"display_name": "x"}),
    ("/logout", {}),
]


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


def create_item(app, client):
    """A category and one item (id 1) owned by a registered user."""
    add_category(app)
    token = register_user(client, "alice")
    resp = client.post("/api/items", json={
        "name": "Desk",
        "category": "books",
        "trade_method": "自提",
        "images": [],
        "province": "浙江省", "city": "杭州市", "district": "西湖区",
    }, headers=auth_header(token))
    assert resp.status_code == 201
    return resp.get_json()["id"]


def table_counts(app):
    with app.app_context():
        from app.db import get_db

        conn = get_db()
        return {
            table: conn.execute(
                "SELECT COUNT(*) FROM %s" % table
            ).fetchone()[0]
            for table in TABLES
        }


@pytest.mark.parametrize("path", PRIVATE_PAGES)
def test_anonymous_private_page_redirects_to_login(client, path):
    resp = client.get(path)
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"
    assert resp.headers["Content-Type"].startswith("text/html")


@pytest.mark.parametrize("path,data", WRITE_ROUTES)
def test_anonymous_write_redirects_and_changes_nothing(
    app, client, path, data
):
    create_item(app, client)
    before = table_counts(app)
    resp = client.post(path, data=data)
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"
    assert table_counts(app) == before


def test_public_pages_are_open(app, client):
    item_id = create_item(app, client)
    for path in ("/", "/items/%d" % item_id, "/login", "/register"):
        resp = client.get(path)
        assert resp.status_code == 200, path
    # 上传图片路由不需要登录：文件不存在时是 404 而不是重定向
    resp = client.get("/uploads/missing.png")
    assert resp.status_code == 404


def test_page_errors_are_html_not_json(client, web_login):
    register_user(client, "alice")
    web_login("alice")
    resp = client.post("/items/new", data={"name": ""})
    assert resp.status_code == 400
    assert resp.headers["Content-Type"].startswith("text/html")
    # 单引号在模板中被转义为 &#39;
    assert "Missing required field" in resp.data.decode()
