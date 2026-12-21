import sqlite3

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS User (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username VARCHAR(64) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS Category (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(64) NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS Item (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    seller_id INTEGER NOT NULL,
    category_id INTEGER NOT NULL,
    name VARCHAR(128) NOT NULL,
    description TEXT,
    trade_method VARCHAR(32) NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT '正常',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (seller_id) REFERENCES User(id),
    FOREIGN KEY (category_id) REFERENCES Category(id)
);
CREATE TABLE IF NOT EXISTS ItemImage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    url VARCHAR(512) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (item_id) REFERENCES Item(id)
);
CREATE TABLE IF NOT EXISTS ExchangeRequest (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_user_id INTEGER NOT NULL,
    target_item_id INTEGER NOT NULL,
    request_type VARCHAR(16) NOT NULL,
    trade_method VARCHAR(32) NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT '待处理',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (from_user_id) REFERENCES User(id),
    FOREIGN KEY (target_item_id) REFERENCES Item(id)
);
CREATE TABLE IF NOT EXISTS Trade (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT '待处理',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    FOREIGN KEY (request_id) REFERENCES ExchangeRequest(id)
);
CREATE TABLE IF NOT EXISTS Notification (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recipient_id INTEGER NOT NULL,
    actor_id INTEGER NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    content TEXT NOT NULL,
    related_type VARCHAR(32) NOT NULL,
    related_id INTEGER NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (recipient_id) REFERENCES User(id),
    FOREIGN KEY (actor_id) REFERENCES User(id)
);
CREATE TABLE IF NOT EXISTS Review (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trade_id INTEGER NOT NULL,
    reviewer_id INTEGER NOT NULL,
    reviewee_id INTEGER NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (trade_id, reviewer_id),
    FOREIGN KEY (trade_id) REFERENCES Trade(id),
    FOREIGN KEY (reviewer_id) REFERENCES User(id),
    FOREIGN KEY (reviewee_id) REFERENCES User(id)
);
"""


def _ensure_user_profile_columns(connection):
    rows = connection.execute("PRAGMA table_info(User)").fetchall()
    names = set()
    for row in rows:
        names.add(row[1])
    if "display_name" not in names:
        connection.execute(
            "ALTER TABLE User ADD COLUMN display_name VARCHAR(64)"
        )
    if "bio" not in names:
        connection.execute(
            "ALTER TABLE User ADD COLUMN bio VARCHAR(255)"
        )


def init_db(connection):
    connection.executescript(SCHEMA)
    _ensure_user_profile_columns(connection)
    connection.commit()


def get_db():
    if "db" not in g:
        database = current_app.config["DATABASE"]
        if database == ":memory:":
            connection = current_app.config.setdefault(
                "_db_conn", sqlite3.connect(":memory:")
            )
        else:
            connection = sqlite3.connect(database)
        connection.row_factory = sqlite3.Row
        g.db = connection
    return g.db


def init_db_for_app(app):
    with app.app_context():
        init_db(get_db())
