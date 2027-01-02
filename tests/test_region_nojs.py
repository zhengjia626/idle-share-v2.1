"""首页 / 发布 / 编辑页的地区下拉：无 JavaScript 时仍可使用。

服务端按已选省/市/区县渲染下级选项（首页逐级收窄；发布 / 编辑页首屏
渲染全部省份与城市），前端 JS 仅负责无刷新联动。
"""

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


def create_item(client, token, **division):
    payload = {
        "name": "Desk",
        "category": "books",
        "trade_method": "自提",
        "images": [],
    }
    payload.update(division)
    resp = client.post(
        "/api/items", json=payload, headers=auth_header(token)
    )
    assert resp.status_code == 201
    return resp.get_json()["id"]


# ------------------------------------------------- 首页服务端渲染下级


def test_index_no_province_city_options_empty(app, client):
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert '<select name="province" id="filter-province">' in html
    # 未选省时，市以下选项为空
    city_block = html.split('<select name="city" id="filter-city">')[1]
    city_block = city_block.split("</select>")[0]
    assert 'value="杭州市"' not in city_block


def test_index_select_province_renders_its_cities(app, client):
    resp = client.get("/?province=浙江省")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert 'value="杭州市"' in html
    assert 'value="宁波市"' in html
    # 其他省份的城市不应出现
    assert 'value="广州市"' not in html


def test_index_select_city_renders_its_districts(app, client):
    resp = client.get("/?province=浙江省&city=杭州市")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert 'value="西湖区"' in html
    assert 'value="余杭区"' in html
    assert 'value="天河区"' not in html


def test_index_select_district_renders_its_streets(app, client):
    resp = client.get("/?province=浙江省&city=杭州市&district=西湖区")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert 'value="文新街道"' in html


def test_index_select_street_filters_items(app, client):
    token = register_user(client)
    add_category(app)
    create_item(
        client, token,
        province="浙江省", city="杭州市", district="西湖区", street="文新街道",
    )
    create_item(
        client, token,
        province="广东省", city="深圳市", district="南山区",
    )
    resp = client.get("/?province=浙江省&city=杭州市&district=西湖区&street=文新街道")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "Desk" in html


# ------------------------------------------------- 发布 / 编辑页服务端渲染首屏


def test_new_item_page_renders_provinces_and_cities(app, client, web_login):
    register_user(client, "alice")
    web_login("alice")
    add_category(app)
    resp = client.get("/items/new")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert '<select name="province" id="pub-province">' in html
    assert 'value="浙江省"' in html
    assert 'value="北京市"' in html
    assert 'value="杭州市"' in html
    assert 'value="广州市"' in html
    # 区县 / 街道依赖前端 JS 按需加载，首屏为空
    district_block = html.split('<select name="district"')[1]
    district_block = district_block.split("</select>")[0]
    assert 'value="西湖区"' not in district_block


def test_edit_item_page_renders_saved_region(app, client, web_login):
    token = register_user(client, "alice")
    add_category(app)
    web_login("alice")
    item_id = create_item(
        client, token,
        province="浙江省", city="杭州市", district="西湖区", street="文新街道",
    )
    resp = client.get("/items/%d/edit" % item_id)
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert 'value="浙江省" selected' in html
    assert 'value="杭州市" selected' in html


# ------------------------------------------------- 静态数据供 server 渲染使用


def test_server_cascade_options_is_loadable(app):
    with app.app_context():
        opts = regions.cascade_options(province="浙江省")
        assert "杭州市" in opts["city"]
        assert "宁波市" in opts["city"]
        assert "广州市" not in opts["city"]

        opts = regions.cascade_options(
            province="浙江省", city="杭州市",
        )
        assert "西湖区" in opts["district"]
        assert "余杭区" in opts["district"]

        opts = regions.cascade_options(
            province="浙江省", city="杭州市", district="西湖区",
        )
        assert "文新街道" in opts["street"]

        # 未选省时，市以下为空
        opts = regions.cascade_options()
        assert opts["province"] and "浙江省" in opts["province"]
        assert opts["city"] == []
        assert opts["district"] == []
        assert opts["street"] == []


def test_form_region_options_has_all_provinces_and_cities(app):
    with app.app_context():
        opts = regions.form_region_options()
        assert len(opts["province"]) == 31
        assert "浙江省" in opts["province"]
        assert "杭州市" in opts["city"]
        assert "广州市" in opts["city"]
        assert opts["district"] == []
        assert opts["street"] == []
