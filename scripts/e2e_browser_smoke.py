#!/usr/bin/env python3
"""浏览器端 E2E 冒烟（Playwright，无头）。

验证真实浏览器下的关键路径（CI 的 API 测试覆盖不到）：

1. 首页可打开并渲染
2. 首页省 → 市四级联动（前端 JS 按需加载行政区划）
3. 提交地区筛选后结果页正常
4. 演示账号登录
5. 发布页的地区下拉首屏由服务端渲染，选省后 JS 填出城市

用法：
    python scripts/e2e_browser_smoke.py

环境变量（可选）：
    IDLE_SHARE_BASE_URL     默认 http://127.0.0.1:5001
    IDLE_SHARE_DEMO_USER    默认 linxiao
    IDLE_SHARE_DEMO_PASSWORD 默认 demo1234
"""
import os
import sys


def main():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("SKIP: playwright 未安装"
              "（pip install playwright && playwright install chromium）")
        return 0

    base = os.environ.get("IDLE_SHARE_BASE_URL", "http://127.0.0.1:5001")
    username = os.environ.get("IDLE_SHARE_DEMO_USER", "linxiao")
    password = os.environ.get("IDLE_SHARE_DEMO_PASSWORD", "demo1234")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_default_timeout(15000)

        # 1. 首页
        resp = page.goto(base + "/")
        assert resp.status == 200, resp.status
        assert "闲置物品列表" in page.content(), "首页未渲染物品列表"

        # 2. 省 → 市联动（JS 按需加载）
        page.select_option('select[name="province"]', "浙江省")
        page.wait_for_function(
            "() => document.querySelectorAll("
            "'select[name=\"city\"] option').length > 1"
        )
        city_options = page.locator(
            'select[name="city"] option'
        ).all_text_contents()
        assert "杭州市" in city_options, city_options

        # 3. 提交地区筛选
        page.select_option('select[name="city"]', "杭州市")
        page.click('form.search-form button[type="submit"]')
        page.wait_for_load_state("load")
        assert "province" in page.url, page.url
        assert "item-card" in page.content(), "筛选结果未渲染物品卡片"

        # 4. 登录演示账号
        page.goto(base + "/login")
        page.fill('input[name="username"]', username)
        page.fill('input[name="password"]', password)
        page.click('button[type="submit"]')
        page.wait_for_url(base + "/")
        assert username in page.content(), "登录后未显示用户名"

        # 5. 发布页：省下拉由服务端渲染（31 省 + 不限 = 32），
        #    选省后 JS 按需加载城市
        page.goto(base + "/items/new")
        province_count = page.locator(
            'select[name="province"] option'
        ).count()
        assert province_count == 32, province_count
        page.select_option('select[name="province"]', "浙江省")
        page.wait_for_function(
            "() => document.querySelectorAll("
            "'select[name=\"city\"] option').length > 1"
        )

        browser.close()

    print("BROWSER SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
