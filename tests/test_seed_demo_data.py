import importlib.util
import sqlite3
from pathlib import Path

_here = Path(__file__).parent
_spec = importlib.util.spec_from_file_location(
    "seed_demo",
    _here.parent / "scripts" / "seed_demo_data.py",
)
seed_demo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(seed_demo)


def _connect(db_path):
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def test_seed_creates_documented_demo_dataset(tmp_path):
    db_path = tmp_path / "demo.db"
    upload_dir = tmp_path / "uploads"
    summary = seed_demo.seed(str(db_path), str(upload_dir))
    expected = {
        "分类": 6,
        "用户": 3,
        "物品": 6,
        "图片": 6,
        "请求": 3,
        "协商消息": 4,
        "交易": 2,
        "评价": 1,
        "通知": 10,
    }
    assert summary == expected


def test_seed_dataset_statuses_and_urls(tmp_path):
    db_path = tmp_path / "demo.db"
    upload_dir = tmp_path / "uploads"
    seed_demo.seed(str(db_path), str(upload_dir))
    conn = _connect(db_path)
    try:
        items = conn.execute("SELECT status FROM Item").fetchall()
        assert len(items) == 6
        assert sum(1 for r in items if r["status"] == "正常") == 5
        assert sum(1 for r in items if r["status"] == "已下架") == 1
        requests = conn.execute(
            "SELECT status, offered_item_id FROM ExchangeRequest"
        ).fetchall()
        assert sorted(r["status"] for r in requests) == [
            "已接受", "已接受", "待处理",
        ]
        swap = [r for r in requests if r["status"] == "待处理"]
        assert len(swap) == 1
        assert swap[0]["offered_item_id"] is not None
        images = conn.execute("SELECT url FROM ItemImage").fetchall()
        assert len(images) == 6
        assert all(r["url"].startswith("/uploads/") for r in images)
        reviews = conn.execute("SELECT rating FROM Review").fetchall()
        assert len(reviews) == 1
        assert reviews[0]["rating"] == 5
    finally:
        conn.close()
    assert len(list(upload_dir.iterdir())) == 6
