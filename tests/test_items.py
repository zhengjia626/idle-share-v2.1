import io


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
        "images": [{"url": "http://example.com/desk.jpg"}],
        "province": "浙江省",
        "city": "杭州市",
        "district": "西湖区",
        "street": "文新街道",
    }
    payload.update(overrides)
    return client.post(
        "/api/items",
        json=payload,
        headers=auth_header(token),
    )


def test_create_item_success(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["status"] == "正常"
    assert len(body["images"]) == 1


def test_create_item_missing_name(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token, name="")
    assert resp.status_code == 400


def test_create_item_invalid_image(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(
        client, token, images=[{"url": "http://example.com/a.gif"}]
    )
    assert resp.status_code == 422


def test_list_items(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    assert resp.status_code == 201
    list_resp = client.get("/api/items", headers=auth_header(token))
    assert list_resp.status_code == 200
    body = list_resp.get_json()
    assert body["total"] == 1
    assert len(body["data"]) == 1


def test_list_items_requires_token(client):
    resp = client.get("/api/items")
    assert resp.status_code == 401


def test_get_item(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    item_id = resp.get_json()["id"]
    get_resp = client.get(
        "/api/items/%d" % item_id, headers=auth_header(token)
    )
    assert get_resp.status_code == 200
    miss_resp = client.get(
        "/api/items/9999", headers=auth_header(token)
    )
    assert miss_resp.status_code == 404


def test_update_item(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    item_id = resp.get_json()["id"]
    patch_resp = client.patch(
        "/api/items/%d" % item_id,
        json={"name": "New Desk"},
        headers=auth_header(token),
    )
    assert patch_resp.status_code == 200
    get_resp = client.get(
        "/api/items/%d" % item_id, headers=auth_header(token)
    )
    assert get_resp.get_json()["name"] == "New Desk"


def test_archive_item(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    item_id = resp.get_json()["id"]
    archive_resp = client.post(
        "/api/items/%d/archive" % item_id, headers=auth_header(token)
    )
    assert archive_resp.status_code == 200
    body = archive_resp.get_json()
    assert body["status"] == "已下架"
    list_resp = client.get("/api/items", headers=auth_header(token))
    assert list_resp.get_json()["total"] == 0


def test_delete_item(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    item_id = resp.get_json()["id"]
    delete_resp = client.delete(
        "/api/items/%d" % item_id, headers=auth_header(token)
    )
    assert delete_resp.status_code == 200
    assert delete_resp.get_json() == {"deleted": True}
    get_resp = client.get(
        "/api/items/%d" % item_id, headers=auth_header(token)
    )
    assert get_resp.status_code == 404


def test_new_item_first_in_list(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    assert resp.status_code == 201
    list_resp = client.get("/api/items", headers=auth_header(token))
    body = list_resp.get_json()
    assert body["data"][0]["id"] == resp.get_json()["id"]


def test_deleted_item_not_in_list(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    item_id = resp.get_json()["id"]
    client.delete(
        "/api/items/%d" % item_id, headers=auth_header(token)
    )
    list_resp = client.get("/api/items", headers=auth_header(token))
    assert list_resp.get_json()["total"] == 0


def test_get_item_returns_detail_fields(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    item_id = resp.get_json()["id"]
    get_resp = client.get(
        "/api/items/%d" % item_id, headers=auth_header(token)
    )
    assert get_resp.status_code == 200
    body = get_resp.get_json()
    for field in ("name", "description", "trade_method", "status",
                  "created_at"):
        assert field in body
    assert body["category"] == "books"
    assert body["images"] == ["http://example.com/desk.jpg"]


def test_list_items_default_per_page(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    assert resp.status_code == 201
    list_resp = client.get("/api/items", headers=auth_header(token))
    body = list_resp.get_json()
    assert body["per_page"] == 20


def test_list_items_includes_category_name(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    assert resp.status_code == 201
    list_resp = client.get("/api/items", headers=auth_header(token))
    body = list_resp.get_json()
    assert body["data"][0]["category"] == "books"


def test_upload_item_image_success(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    item_id = resp.get_json()["id"]
    png = b"\x89PNG\r\n\x1a\n" + b"pngdata"
    data = {"image": (io.BytesIO(png), "photo.png")}
    resp = client.post(
        "/api/items/%d/images" % item_id,
        data=data,
        content_type="multipart/form-data",
        headers=auth_header(token),
    )
    assert resp.status_code == 201
    body = resp.get_json()
    assert len(body["images"]) == 2
    assert body["images"][1].startswith("/uploads/")


def test_upload_item_image_invalid_ext(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    item_id = resp.get_json()["id"]
    data = {"image": (io.BytesIO(b"gifdata"), "photo.gif")}
    resp = client.post(
        "/api/items/%d/images" % item_id,
        data=data,
        content_type="multipart/form-data",
        headers=auth_header(token),
    )
    assert resp.status_code == 422


def test_upload_item_image_too_large(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    item_id = resp.get_json()["id"]
    data = {
        "image": (io.BytesIO(b"x" * (5 * 1024 * 1024 + 1)),
                  "big.png")
    }
    resp = client.post(
        "/api/items/%d/images" % item_id,
        data=data,
        content_type="multipart/form-data",
        headers=auth_header(token),
    )
    assert resp.status_code == 422


def test_upload_item_image_missing(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token)
    item_id = resp.get_json()["id"]
    resp = client.post(
        "/api/items/%d/images" % item_id,
        headers=auth_header(token),
    )
    assert resp.status_code == 400


def test_upload_item_image_not_found(app, client):
    token = register_user(client)
    data = {"image": (io.BytesIO(b"pngdata"), "photo.png")}
    resp = client.post(
        "/api/items/999/images",
        data=data,
        content_type="multipart/form-data",
        headers=auth_header(token),
    )
    assert resp.status_code == 404


def test_list_items_paginates_at_twenty(app, client):
    token = register_user(client)
    add_category(app)
    ids = []
    for i in range(21):
        resp = create_item(client, token, name="Item %d" % i)
        assert resp.status_code == 201
        ids.append(resp.get_json()["id"])
    first = client.get(
        "/api/items?page=1", headers=auth_header(token)
    ).get_json()
    assert first["total"] == 21
    assert first["per_page"] == 20
    assert len(first["data"]) == 20
    second = client.get(
        "/api/items?page=2", headers=auth_header(token)
    ).get_json()
    assert second["total"] == 21
    assert len(second["data"]) == 1
    ids_first = {row["id"] for row in first["data"]}
    ids_second = {row["id"] for row in second["data"]}
    assert ids_first.isdisjoint(ids_second)
    assert first["data"][0]["id"] == ids[-1]


def test_upload_item_image_accepts_exactly_five_megabytes(app, client):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token).get_json()["id"]
    png = b"\x89PNG\r\n\x1a\n" + b"x" * (5 * 1024 * 1024 - 8)
    assert len(png) == 5 * 1024 * 1024
    data = {"image": (io.BytesIO(png), "exact.png")}
    resp = client.post(
        "/api/items/%d/images" % item_id,
        data=data,
        content_type="multipart/form-data",
        headers=auth_header(token),
    )
    assert resp.status_code == 201
    url = resp.get_json()["images"][-1]
    assert url.startswith("/uploads/")
    served = client.get(url)
    assert served.status_code == 200
    assert served.data == png


def test_create_item_rejects_invalid_trade_method(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token, trade_method="空投")
    assert resp.status_code == 400


def test_create_item_rejects_non_string_description(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token, description=123)
    assert resp.status_code == 400


def test_create_item_rejects_images_not_list(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(
        client, token, images="http://example.com/desk.jpg"
    )
    assert resp.status_code == 400


def test_create_item_rejects_non_object_image(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(
        client, token, images=["http://example.com/desk.jpg"]
    )
    assert resp.status_code == 422


def test_create_item_rejects_non_string_image_url(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token, images=[{"url": 123}])
    assert resp.status_code == 422


def test_create_item_rejects_unknown_category(app, client):
    token = register_user(client)
    add_category(app)
    resp = create_item(client, token, category="toys")
    assert resp.status_code == 400


def test_upload_image_to_archived_item_returns_404(app, client):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token).get_json()["id"]
    resp = client.post(
        "/api/items/%d/archive" % item_id,
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    png = b"\x89PNG\r\n\x1a\n" + b"pngdata"
    resp = client.post(
        "/api/items/%d/images" % item_id,
        data={"image": (io.BytesIO(png), "photo.png")},
        content_type="multipart/form-data",
        headers=auth_header(token),
    )
    assert resp.status_code == 404


def test_patch_item_requires_updatable_field(app, client):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token).get_json()["id"]
    resp = client.patch(
        "/api/items/%d" % item_id, json={}, headers=auth_header(token)
    )
    assert resp.status_code == 400


def test_patch_item_rejects_non_string_description(app, client):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token).get_json()["id"]
    resp = client.patch(
        "/api/items/%d" % item_id,
        json={"description": 123},
        headers=auth_header(token),
    )
    assert resp.status_code == 400


def test_patch_item_rejects_invalid_trade_method(app, client):
    token = register_user(client)
    add_category(app)
    item_id = create_item(client, token).get_json()["id"]
    resp = client.patch(
        "/api/items/%d" % item_id,
        json={"trade_method": "空投"},
        headers=auth_header(token),
    )
    assert resp.status_code == 400
