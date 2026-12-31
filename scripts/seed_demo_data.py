"""Seed a demo dataset for local walkthroughs of idle-share-v2.

Usage:
    .venv/bin/python scripts/seed_demo_data.py \
        --db /tmp/idle-share-demo.db \
        --uploads /tmp/idle-share-demo-uploads --reset

The seeded dataset covers every implemented module: items with images,
swap/deal requests, a negotiation thread, trades, a review and the
notifications they generate.  Demo accounts share one password.

See docs/guides/18-local-demo-and-test-guide.md for the walkthrough.
"""
import argparse
import io
import os
import shutil
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from app.db import get_db  # noqa: E402

PASSWORD = "demo1234"
CATEGORIES = ["图书", "家具", "数码", "家电", "服饰", "户外"]
USERS = ["linxiao", "chenmo", "suqing"]

# owner, name, category, description, trade method, image colour
ITEMS = [
    ("linxiao", "北欧风床头灯", "家具",
     "暖光 LED，阅读亮度三档，含原包装。", "自提",
     (247, 214, 160)),
    ("linxiao", "《人类简史》精装版", "图书",
     "几乎全新，无笔记，书角平整。", "邮寄",
     (200, 160, 120)),
    ("chenmo", "捷安特通勤自行车", "户外",
     "26 寸，车况良好，刚换新轮胎。", "线下交换",
     (120, 170, 200)),
    ("chenmo", "折叠办公椅", "家具",
     "人体工学款，可折叠收纳。", "自提",
     (180, 180, 190)),
    ("suqing", "Kindle Paperwhite 4", "数码",
     "8G 内存，无划痕，含原装保护套。", "邮寄",
     (160, 190, 230)),
    ("suqing", "宜家白橡木小方桌", "家具",
     "60cm 见方，适合卧室或阳台。", "自提",
     (210, 185, 150)),
]


def png_bytes(width, height, rgb):
    """Build a solid-colour PNG without third-party dependencies."""
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))

    def chunk(tag, data):
        payload = tag + data
        crc = zlib.crc32(payload) & 0xffffffff
        return (struct.pack(">I", len(data)) + payload
                + struct.pack(">I", crc))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))


def reset_path(path):
    """Remove a database file or upload directory."""
    if os.path.isdir(path):
        shutil.rmtree(path)
    elif os.path.exists(path):
        os.remove(path)


def api(client, method, url, token=None, **kwargs):
    """Call the JSON API and fail loudly on unexpected status."""
    headers = kwargs.pop("headers", {})
    if token:
        headers["Authorization"] = "Bearer " + token
    resp = getattr(client, method)(url, headers=headers, **kwargs)
    if resp.status_code >= 400:
        raise SystemExit(
            "%s %s -> %d %s" % (method, url, resp.status_code,
                                resp.get_data(as_text=True)[:200])
        )
    return resp


def register(client, username):
    resp = api(client, "post", "/api/auth/register",
               json={"username": username,
                     "email": username + "@example.com",
                     "password": PASSWORD})
    return resp.get_json()["token"]


def create_item(client, token, name, category, desc, method, colour):
    resp = api(client, "post", "/api/items", token=token,
               json={"name": name, "category": category,
                     "trade_method": method, "description": desc,
                     "images": [],
                     "province": "浙江省", "city": "杭州市",
                     "district": "西湖区", "street": "文新街道"})
    item_id = resp.get_json()["id"]
    api(client, "post", "/api/items/%d/images" % item_id, token=token,
        data={"image": (io.BytesIO(png_bytes(64, 64, colour)),
                        "demo.png")},
        content_type="multipart/form-data")
    return item_id


def seed(db_path, upload_dir):
    """Create the demo database and return a summary dict."""
    parent = os.path.dirname(os.path.abspath(db_path))
    os.makedirs(parent, exist_ok=True)
    app = create_app({
        "DATABASE": db_path,
        "UPLOAD_FOLDER": upload_dir,
        "TESTING": True,
    })
    client = app.test_client()

    with app.app_context():
        conn = get_db()
        for name in CATEGORIES:
            conn.execute("INSERT INTO Category (name) VALUES (?)", (name,))
        conn.commit()

    tokens = {name: register(client, name) for name in USERS}
    ids = {}
    for owner, name, cat, desc, method, colour in ITEMS:
        ids[name] = create_item(
            client, tokens[owner], name, cat, desc, method, colour)

    lamp = ids["北欧风床头灯"]
    chair = ids["折叠办公椅"]
    table = ids["宜家白橡木小方桌"]
    kind = ids["Kindle Paperwhite 4"]

    # Deal request with a negotiation thread, accepted but not completed.
    resp = api(client, "post", "/api/requests", token=tokens["chenmo"],
               json={"target_item_id": lamp, "request_type": "成交",
                     "trade_method": "自提"})
    deal_id = resp.get_json()["id"]
    api(client, "post", "/api/requests/%d/messages" % deal_id,
        token=tokens["chenmo"],
        json={"content": "你好，床头灯还在吗？周末可以自提。"})
    api(client, "post", "/api/requests/%d/respond" % deal_id,
        token=tokens["linxiao"], json={"respond": "accept"})
    api(client, "post", "/api/requests/%d/messages" % deal_id,
        token=tokens["linxiao"],
        json={"content": "在的，周六下午都可以，地址发你。"})
    api(client, "post", "/api/requests/%d/messages" % deal_id,
        token=tokens["chenmo"],
        json={"content": "好的，那我周六下午过去拿。"})

    # Swap request waiting for the seller's answer.
    resp = api(client, "post", "/api/requests", token=tokens["suqing"],
               json={"target_item_id": chair, "offered_item_id": table,
                     "request_type": "交换", "trade_method": "线下交换"})
    swap_id = resp.get_json()["id"]
    api(client, "post", "/api/requests/%d/messages" % swap_id,
        token=tokens["suqing"],
        json={"content": "用小方桌换你的办公椅，可以吗？"})

    # Deal request completed end to end, including a review.
    resp = api(client, "post", "/api/requests", token=tokens["linxiao"],
               json={"target_item_id": kind, "request_type": "成交",
                     "trade_method": "邮寄"})
    done_id = resp.get_json()["id"]
    api(client, "post", "/api/requests/%d/respond" % done_id,
        token=tokens["suqing"], json={"respond": "accept"})
    trades = api(client, "get", "/api/trades",
                 token=tokens["suqing"]).get_json()["data"]
    trade_id = [t["id"] for t in trades if t["request_id"] == done_id][0]
    api(client, "patch", "/api/trades/%d" % trade_id, token=tokens["linxiao"],
        json={"action": "accept"})
    api(client, "post", "/api/trades/%d/complete" % trade_id,
        token=tokens["linxiao"])
    api(client, "post", "/api/trades/%d/reviews" % trade_id,
        token=tokens["linxiao"],
        json={"rating": 5, "comment": "卖家很爽快，包装完好。"})

    with app.app_context():
        conn = get_db()

        def count(table):
            return conn.execute(
                "SELECT COUNT(*) FROM %s" % table).fetchone()[0]

        summary = {
            "分类": count("Category"),
            "用户": count('"User"'),
            "物品": count("Item"),
            "图片": count("ItemImage"),
            "请求": count("ExchangeRequest"),
            "协商消息": count("Message"),
            "交易": count("Trade"),
            "评价": count("Review"),
            "通知": count("Notification"),
        }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="/tmp/idle-share-demo.db",
                        help="demo database path")
    parser.add_argument("--uploads", default="/tmp/idle-share-demo-uploads",
                        help="demo upload folder")
    parser.add_argument("--reset", action="store_true",
                        help="remove the database and uploads first")
    args = parser.parse_args()

    if args.reset:
        reset_path(args.db)
        reset_path(args.uploads)

    summary = seed(args.db, args.uploads)
    print("演示数据已生成")
    for key, value in summary.items():
        print("  %-6s %d" % (key, value))
    print("数据库: %s" % args.db)
    print("上传目录: %s" % args.uploads)
    print("登录账号: %s    密码: %s"
          % (" / ".join(USERS), PASSWORD))


if __name__ == "__main__":
    main()
