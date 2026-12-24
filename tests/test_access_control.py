import io
import os

import pytest

from app import create_app

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"pngdata"
JPG_BYTES = b"\xff\xd8\xff" + b"jpgdata"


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


def create_item(client, token, **overrides):
    payload = {
        "name": "Desk",
        "category": "books",
        "trade_method": "自提",
        "images": [],
    }
    payload.update(overrides)
    resp = client.post(
        "/api/items", json=payload, headers=auth_header(token)
    )
    assert resp.status_code == 201
    return resp.get_json()


def create_request(client, token, item_id):
    resp = client.post(
        "/api/requests",
        json={
            "target_item_id": item_id,
            "request_type": "交换",
            "trade_method": "自提",
        },
        headers=auth_header(token),
    )
    assert resp.status_code == 201
    return resp.get_json()["id"]


def upload_image(client, token, item_id, filename, data):
    return client.post(
        "/api/items/%d/images" % item_id,
        data={"image": (io.BytesIO(data), filename)},
        content_type="multipart/form-data",
        headers=auth_header(token),
    )


def get_item(client, token, item_id):
    resp = client.get(
        "/api/items/%d" % item_id, headers=auth_header(token)
    )
    assert resp.status_code == 200
    return resp.get_json()


def get_request(client, token, request_id):
    resp = client.get("/api/requests", headers=auth_header(token))
    assert resp.status_code == 200
    for row in resp.get_json()["data"]:
        if row["id"] == request_id:
            return row
    return None


def trade_count(client, token):
    resp = client.get("/api/trades", headers=auth_header(token))
    assert resp.status_code == 200
    return resp.get_json()["total"]


@pytest.fixture
def parties(app, client):
    """A seller with an item and a requester with a pending request."""
    add_category(app)
    seller = register_user(client, "seller")
    requester = register_user(client, "requester")
    outsider = register_user(client, "outsider")
    item = create_item(client, seller)
    request_id = create_request(client, requester, item["id"])
    return {
        "seller": seller,
        "requester": requester,
        "outsider": outsider,
        "item": item,
        "request_id": request_id,
    }


# --- 物品管理：仅发布者（验收 1、2） ---


def test_non_owner_cannot_update_item(client, parties):
    resp = client.patch(
        "/api/items/%d" % parties["item"]["id"],
        json={"name": "Hijacked"},
        headers=auth_header(parties["outsider"]),
    )
    assert resp.status_code == 403
    item = get_item(client, parties["outsider"], parties["item"]["id"])
    assert item["name"] == "Desk"


def test_non_owner_cannot_archive_item(client, parties):
    resp = client.post(
        "/api/items/%d/archive" % parties["item"]["id"],
        headers=auth_header(parties["outsider"]),
    )
    assert resp.status_code == 403
    item = get_item(client, parties["outsider"], parties["item"]["id"])
    assert item["status"] == "正常"


def test_non_owner_cannot_delete_item(client, parties):
    resp = client.delete(
        "/api/items/%d" % parties["item"]["id"],
        headers=auth_header(parties["outsider"]),
    )
    assert resp.status_code == 403
    item = get_item(client, parties["outsider"], parties["item"]["id"])
    assert item["id"] == parties["item"]["id"]


def test_non_owner_cannot_upload_image(app, client, parties):
    resp = upload_image(
        client, parties["outsider"], parties["item"]["id"],
        "photo.png", PNG_BYTES,
    )
    assert resp.status_code == 403
    item = get_item(client, parties["seller"], parties["item"]["id"])
    assert item["images"] == []
    assert os.listdir(app.config["UPLOAD_FOLDER"]) == []


def test_owner_can_manage_item(client, parties):
    item_id = parties["item"]["id"]
    headers = auth_header(parties["seller"])
    resp = client.patch(
        "/api/items/%d" % item_id, json={"name": "New Desk"},
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.get_json()["name"] == "New Desk"
    resp = upload_image(
        client, parties["seller"], item_id, "photo.png", PNG_BYTES
    )
    assert resp.status_code == 201
    resp = client.post("/api/items/%d/archive" % item_id, headers=headers)
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "已下架"
    resp = client.delete("/api/items/%d" % item_id, headers=headers)
    assert resp.status_code == 200
    assert resp.get_json() == {"deleted": True}


# --- 请求操作：按角色（验收 3、4、5） ---


@pytest.mark.parametrize("role", ["requester", "outsider"])
def test_non_seller_cannot_respond(client, parties, role):
    resp = client.post(
        "/api/requests/%d/respond" % parties["request_id"],
        json={"respond": "accept"},
        headers=auth_header(parties[role]),
    )
    assert resp.status_code == 403
    row = get_request(client, parties["seller"], parties["request_id"])
    assert row["status"] == "待处理"
    assert trade_count(client, parties["seller"]) == 0


@pytest.mark.parametrize("role", ["seller", "outsider"])
def test_non_requester_cannot_cancel(client, parties, role):
    resp = client.post(
        "/api/requests/%d/cancel" % parties["request_id"],
        headers=auth_header(parties[role]),
    )
    assert resp.status_code == 403
    row = get_request(client, parties["seller"], parties["request_id"])
    assert row["status"] == "待处理"


@pytest.mark.parametrize("role", ["seller", "outsider"])
def test_non_requester_cannot_change_trade_method(client, parties, role):
    resp = client.patch(
        "/api/requests/%d" % parties["request_id"],
        json={"trade_method": "邮寄"},
        headers=auth_header(parties[role]),
    )
    assert resp.status_code == 403
    row = get_request(client, parties["seller"], parties["request_id"])
    assert row["trade_method"] == "自提"


def test_seller_can_respond_and_requester_can_cancel(client, parties):
    resp = client.post(
        "/api/requests/%d/respond" % parties["request_id"],
        json={"respond": "accept"},
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "已接受"
    assert trade_count(client, parties["seller"]) == 1
    other_id = create_request(
        client, parties["outsider"], parties["item"]["id"]
    )
    resp = client.post(
        "/api/requests/%d/cancel" % other_id,
        headers=auth_header(parties["outsider"]),
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "已取消"


def test_role_check_precedes_state_check(client, parties):
    request_id = parties["request_id"]
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "accept"},
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 200
    # 请求已非待处理，无权者仍先得到 403 而不是 409
    resp = client.post(
        "/api/requests/%d/cancel" % request_id,
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 403
    resp = client.post(
        "/api/requests/%d/respond" % request_id,
        json={"respond": "reject"},
        headers=auth_header(parties["outsider"]),
    )
    assert resp.status_code == 403
    resp = client.patch(
        "/api/requests/%d" % request_id,
        json={"trade_method": "邮寄"},
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 403
    # 有权者才轮到状态校验
    resp = client.post(
        "/api/requests/%d/cancel" % request_id,
        headers=auth_header(parties["requester"]),
    )
    assert resp.status_code == 409
    row = get_request(client, parties["seller"], request_id)
    assert row["status"] == "已接受"


@pytest.mark.parametrize("method,path", [
    ("PATCH", "/api/items/999"),
    ("POST", "/api/items/999/archive"),
    ("DELETE", "/api/items/999"),
    ("POST", "/api/items/999/images"),
    ("PATCH", "/api/requests/999"),
    ("POST", "/api/requests/999/respond"),
    ("POST", "/api/requests/999/cancel"),
])
def test_missing_resource_returns_404(client, parties, method, path):
    resp = client.open(
        path,
        method=method,
        json={"name": "X", "respond": "accept", "trade_method": "自提"},
        headers=auth_header(parties["outsider"]),
    )
    assert resp.status_code == 404


# --- 页面：按钮按角色、拒绝按钮、通知已读（验收 6、7、8） ---


def test_requests_page_buttons_are_role_specific(client, parties):
    request_id = parties["request_id"]
    cancel_action = '/requests/%d/cancel"' % request_id

    seller_page = client.get(
        "/requests", headers=auth_header(parties["seller"])
    ).get_data(as_text=True)
    assert 'value="accept"' in seller_page
    assert 'value="reject"' in seller_page
    assert cancel_action not in seller_page

    requester_page = client.get(
        "/requests", headers=auth_header(parties["requester"])
    ).get_data(as_text=True)
    assert cancel_action in requester_page
    assert 'value="accept"' not in requester_page
    assert 'value="reject"' not in requester_page

    outsider_page = client.get(
        "/requests", headers=auth_header(parties["outsider"])
    ).get_data(as_text=True)
    assert 'value="accept"' not in outsider_page
    assert cancel_action not in outsider_page


def test_web_reject_button_rejects_request(client, parties):
    resp = client.post(
        "/requests/%d/respond" % parties["request_id"],
        data={"respond": "reject"},
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 302
    row = get_request(client, parties["seller"], parties["request_id"])
    assert row["status"] == "已拒绝"
    assert trade_count(client, parties["seller"]) == 0


def test_web_requester_cannot_respond(client, parties):
    resp = client.post(
        "/requests/%d/respond" % parties["request_id"],
        data={"respond": "accept"},
        headers=auth_header(parties["requester"]),
    )
    assert resp.status_code == 200
    assert (
        "Only the item owner can respond to this request"
        in resp.get_data(as_text=True)
    )
    row = get_request(client, parties["seller"], parties["request_id"])
    assert row["status"] == "待处理"


def test_web_seller_cannot_cancel(client, parties):
    resp = client.post(
        "/requests/%d/cancel" % parties["request_id"],
        headers=auth_header(parties["seller"]),
    )
    assert resp.status_code == 200
    assert (
        "Only the requester can change this request"
        in resp.get_data(as_text=True)
    )
    row = get_request(client, parties["seller"], parties["request_id"])
    assert row["status"] == "待处理"


def test_web_non_recipient_cannot_mark_notification_read(client, parties):
    headers = auth_header(parties["seller"])
    listing = client.get("/api/notifications", headers=headers)
    nid = listing.get_json()["data"][0]["id"]
    page = client.post(
        "/notifications/%d/read" % nid,
        headers=auth_header(parties["requester"]),
    )
    assert page.status_code == 200
    assert (
        "Not the recipient of this notification"
        in page.get_data(as_text=True)
    )
    listing = client.get("/api/notifications", headers=headers)
    assert listing.get_json()["data"][0]["is_read"] == 0
    resp = client.post("/notifications/%d/read" % nid, headers=headers)
    assert resp.status_code == 302
    listing = client.get("/api/notifications", headers=headers)
    assert listing.get_json()["data"][0]["is_read"] == 1


# --- 图片上传：可访问与校验（验收 9–14） ---


def test_uploaded_image_is_served(client, parties):
    item_id = parties["item"]["id"]
    resp = upload_image(
        client, parties["seller"], item_id, "photo.png", PNG_BYTES
    )
    assert resp.status_code == 201
    url = resp.get_json()["images"][-1]
    assert url.startswith("/uploads/")
    served = client.get(url)
    assert served.status_code == 200
    assert served.headers["Content-Type"] == "image/png"
    assert served.headers["X-Content-Type-Options"] == "nosniff"
    assert served.data == PNG_BYTES
    detail = client.get("/items/%d" % item_id)
    assert 'src="%s"' % url in detail.get_data(as_text=True)


def test_upload_accepts_uppercase_extension(client, parties):
    resp = upload_image(
        client, parties["seller"], parties["item"]["id"],
        "PHOTO.JPG", JPG_BYTES,
    )
    assert resp.status_code == 201
    served = client.get(resp.get_json()["images"][-1])
    assert served.status_code == 200
    assert served.headers["Content-Type"] == "image/jpeg"
    assert served.data == JPG_BYTES


def test_upload_rejects_disguised_content(app, client, parties):
    resp = upload_image(
        client, parties["seller"], parties["item"]["id"],
        "photo.png", b"<html>not an image</html>",
    )
    assert resp.status_code == 422
    item = get_item(client, parties["seller"], parties["item"]["id"])
    assert item["images"] == []
    assert os.listdir(app.config["UPLOAD_FOLDER"]) == []


@pytest.mark.parametrize("filename", [
    "photo.gif",
    "photo.jpeg",
    "photo",
    "photo.png.exe",
])
def test_upload_rejects_other_extensions(client, parties, filename):
    resp = upload_image(
        client, parties["seller"], parties["item"]["id"],
        filename, PNG_BYTES,
    )
    assert resp.status_code == 422


@pytest.mark.parametrize("path", [
    "/uploads/../secret.png",
    "/uploads/..%2fsecret.png",
    "/uploads/%2e%2e/secret.png",
    "/uploads/sub/../../secret.png",
])
def test_upload_path_traversal_returns_404(app, client, path):
    secret = os.path.join(
        os.path.dirname(app.config["UPLOAD_FOLDER"]), "secret.png"
    )
    with open(secret, "wb") as f:
        f.write(PNG_BYTES)
    resp = client.get(path)
    assert resp.status_code == 404
    assert resp.data != PNG_BYTES


def test_legacy_upload_urls_are_normalized(app, client):
    add_category(app)
    token = register_user(client, "seller")
    item = create_item(client, token, images=[
        {"url": "uploads/legacy.png"},
        {"url": "http://example.com/desk.png"},
    ])
    expected = ["/uploads/legacy.png", "http://example.com/desk.png"]
    # 重复启动：已规范化的记录不再变更
    for _ in range(2):
        restarted = create_app({
            "DATABASE": app.config["DATABASE"],
            "TESTING": True,
            "UPLOAD_FOLDER": app.config["UPLOAD_FOLDER"],
        })
        resp = restarted.test_client().get(
            "/api/items/%d" % item["id"], headers=auth_header(token)
        )
        assert resp.status_code == 200
        assert resp.get_json()["images"] == expected
