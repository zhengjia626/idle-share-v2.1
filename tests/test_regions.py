"""标准行政区划：允许「不限」、层级一致性校验、静态数据完整性。"""

import json
import os

import pytest

from app import regions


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
        conn.execute("INSERT INTO Category (name) VALUES (?)", (name,))
        conn.commit()


BASE = {
    "name": "Desk",
    "category": "books",
    "trade_method": "自提",
    "images": [],
}


def post_item(client, token, **division):
    payload = dict(BASE)
    payload.update(division)
    return client.post(
        "/api/items", json=payload, headers=auth_header(token)
    )


def patch_item(client, token, item_id, **fields):
    return client.patch(
        "/api/items/%d" % item_id,
        json=fields,
        headers=auth_header(token),
    )


@pytest.fixture
def seller(app, client):
    add_category(app)
    return register_user(client)


# ---------------------------------------------------------------- 不限


def test_all_levels_blank_means_unspecified(app, client, seller):
    resp = post_item(client, seller)
    assert resp.status_code == 201
    body = resp.get_json()
    for field in regions.REGION_FIELDS:
        assert body[field] is None


def test_blank_strings_are_treated_as_unspecified(app, client, seller):
    resp = post_item(
        client, seller, province="", city="", district="", street="",
    )
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["province"] is None
    assert body["street"] is None


def test_partial_levels_are_accepted(app, client, seller):
    resp = post_item(client, seller, province="浙江省", city="杭州市")
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["province"] == "浙江省"
    assert body["city"] == "杭州市"
    assert body["district"] is None
    assert body["street"] is None


# ------------------------------------------------------- 层级一致性


def test_mismatched_hierarchy_is_rejected(app, client, seller):
    resp = post_item(
        client, seller,
        province="浙江省", city="广州市", district="天河区",
    )
    assert resp.status_code == 400
    assert "Unknown city" in resp.get_json()["error"]["message"]


def test_child_without_parent_is_rejected(app, client, seller):
    resp = post_item(client, seller, city="杭州市")
    assert resp.status_code == 400
    assert "city requires province" in resp.get_json()["error"]["message"]

    resp = post_item(client, seller, province="浙江省", district="西湖区")
    assert resp.status_code == 400
    assert "district requires city" in resp.get_json()["error"]["message"]

    resp = post_item(
        client, seller,
        province="浙江省", city="杭州市", street="文新街道",
    )
    assert resp.status_code == 400
    assert "street requires district" in resp.get_json()["error"]["message"]


def test_unknown_levels_are_rejected(app, client, seller):
    resp = post_item(client, seller, province="火星省")
    assert resp.status_code == 400
    assert "Unknown province" in resp.get_json()["error"]["message"]

    resp = post_item(
        client, seller,
        province="浙江省", city="杭州市", district="不存在区",
    )
    assert resp.status_code == 400
    assert "Unknown district" in resp.get_json()["error"]["message"]

    resp = post_item(
        client, seller,
        province="浙江省", city="杭州市", district="西湖区",
        street="不存在街道",
    )
    assert resp.status_code == 400
    assert "Unknown street" in resp.get_json()["error"]["message"]


def test_non_string_region_value_is_rejected(app, client, seller):
    resp = post_item(client, seller, province=123)
    assert resp.status_code == 400
    assert "must be a string or null" in resp.get_json()["error"]["message"]


# --------------------------------------------------------------- 编辑


def test_edit_can_clear_region(app, client, seller):
    created = post_item(
        client, seller,
        province="浙江省", city="杭州市", district="西湖区",
    ).get_json()
    resp = patch_item(
        client, seller, created["id"],
        province=None, city=None, district=None, street=None,
    )
    assert resp.status_code == 200
    body = resp.get_json()
    for field in regions.REGION_FIELDS:
        assert body[field] is None


def test_edit_partial_update_keeps_other_levels(app, client, seller):
    created = post_item(
        client, seller,
        province="浙江省", city="杭州市", district="西湖区",
    ).get_json()
    resp = patch_item(client, seller, created["id"], street="文新街道")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["province"] == "浙江省"
    assert body["city"] == "杭州市"
    assert body["district"] == "西湖区"
    assert body["street"] == "文新街道"


def test_edit_rejects_inconsistent_partial_update(app, client, seller):
    created = post_item(
        client, seller,
        province="浙江省", city="杭州市", district="西湖区",
    ).get_json()
    resp = patch_item(client, seller, created["id"], city="广州市")
    assert resp.status_code == 400
    assert "Unknown city" in resp.get_json()["error"]["message"]


def test_edit_clearing_parent_clears_children(app, client, seller):
    created = post_item(
        client, seller,
        province="浙江省", city="杭州市", district="西湖区",
        street="文新街道",
    ).get_json()
    resp = patch_item(client, seller, created["id"], province=None)
    assert resp.status_code == 400
    assert "city requires province" in resp.get_json()["error"]["message"]


# ------------------------------------------------- 旧 region 字段


def test_legacy_region_is_not_written(app, client, seller):
    resp = post_item(client, seller, region="北京")
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["region"] is None
    assert body["province"] is None


# ------------------------------------------------- 静态数据完整性


def test_static_division_data_is_loadable(app):
    with app.app_context():
        index = regions.load_index()
        provinces = index["provinces"]
        assert len(provinces) == 31
        names = [entry["name"] for entry in provinces]
        assert len(names) == len(set(names))
        assert "浙江省" in names

        tree = regions.load_province("浙江省")
        assert tree["name"] == "浙江省"
        assert "杭州市" in tree["cities"]
        assert "西湖区" in tree["cities"]["杭州市"]
        assert "文新街道" in tree["cities"]["杭州市"]["西湖区"]

        assert regions.load_province("火星省") is None


def test_every_province_file_has_four_levels(app):
    with app.app_context():
        index = regions.load_index()
        directory = regions._divisions_dir()
        for entry in index["provinces"]:
            path = os.path.join(directory, entry["file"])
            assert os.path.exists(path), path
            with open(path, encoding="utf-8") as handle:
                tree = json.load(handle)
            assert tree["name"] == entry["name"]
            assert tree["cities"], entry["name"]
            for city, districts in tree["cities"].items():
                assert districts, "%s/%s" % (entry["name"], city)
                for district, streets in districts.items():
                    assert streets, "%s/%s/%s" % (
                        entry["name"], city, district,
                    )


def test_street_count_matches_documented_scope(app):
    """Q1-B 决策：全量含街道（约 4 万条）。"""
    with app.app_context():
        index = regions.load_index()
        total = 0
        for entry in index["provinces"]:
            tree = regions.load_province(entry["name"])
            for districts in tree["cities"].values():
                for streets in districts.values():
                    total += len(streets)
        assert total > 40000
