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
    region VARCHAR(64),
    province VARCHAR(64),
    city VARCHAR(64),
    district VARCHAR(64),
    street VARCHAR(64),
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
    offered_item_id INTEGER,
    request_type VARCHAR(16) NOT NULL,
    trade_method VARCHAR(32) NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT '待处理',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (from_user_id) REFERENCES User(id),
    FOREIGN KEY (target_item_id) REFERENCES Item(id),
    FOREIGN KEY (offered_item_id) REFERENCES Item(id)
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
CREATE TABLE IF NOT EXISTS AuthToken (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    token_hash VARCHAR(64) NOT NULL UNIQUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at BIGINT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES User(id)
);
CREATE TABLE IF NOT EXISTS Message (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (request_id) REFERENCES ExchangeRequest(id),
    FOREIGN KEY (sender_id) REFERENCES User(id)
);
"""


def _add_column(connection, table, definition):
    """Add a column to an existing table.

    A concurrent worker may have added it between the PRAGMA check
    and this statement; that race is tolerated, other errors are not.
    """
    try:
        connection.execute(
            "ALTER TABLE %s ADD COLUMN %s" % (table, definition)
        )
    except sqlite3.OperationalError as exc:
        if "duplicate column name" not in str(exc):
            raise


def _ensure_user_profile_columns(connection):
    rows = connection.execute("PRAGMA table_info(User)").fetchall()
    names = set()
    for row in rows:
        names.add(row[1])
    if "display_name" not in names:
        _add_column(connection, "User", "display_name VARCHAR(64)")
    if "bio" not in names:
        _add_column(connection, "User", "bio VARCHAR(255)")


def _ensure_request_offered_item_column(connection):
    """Add ExchangeRequest.offered_item_id to older databases."""
    rows = connection.execute(
        "PRAGMA table_info(ExchangeRequest)"
    ).fetchall()
    names = {row[1] for row in rows}
    if "offered_item_id" not in names:
        _add_column(
            connection, "ExchangeRequest", "offered_item_id INTEGER"
        )


def _ensure_item_region_column(connection):
    """Add Item.region to older databases."""
    rows = connection.execute("PRAGMA table_info(Item)").fetchall()
    names = {row[1] for row in rows}
    if "region" not in names:
        _add_column(connection, "Item", "region VARCHAR(64)")


def _ensure_item_admin_division_columns(connection):
    """Add Item province/city/district/street to older databases."""
    rows = connection.execute("PRAGMA table_info(Item)").fetchall()
    names = {row[1] for row in rows}
    for col in ("province", "city", "district", "street"):
        if col not in names:
            _add_column(connection, "Item", f"{col} VARCHAR(64)")


def _ensure_item_admin_division_indexes(connection):
    """Create indexes for admin division columns (idempotent)."""
    for col in ("province", "city", "district", "street"):
        try:
            connection.execute(
                f"CREATE INDEX IF NOT EXISTS idx_item_{col} ON Item({col})"
            )
        except sqlite3.OperationalError:
            # Index may already exist or column not yet added
            pass


def _ensure_default_category(connection):
    """Make sure the catch-all '其他' category exists (idempotent)."""
    connection.execute(
        "INSERT INTO Category (name)"
        " SELECT ? WHERE NOT EXISTS"
        " (SELECT 1 FROM Category WHERE name = ?)",
        ("其他", "其他"),
    )


def is_postgres_database(database):
    return isinstance(database, str) and database.startswith(
        ("postgres://", "postgresql://")
    )


class PgDbProxy:
    """Adapt a psycopg2 connection to the sqlite3 connection API.

    The application only uses ``execute`` (with fetchone/fetchall
    result cursors), ``executescript``, ``commit`` and ``rollback``;
    psycopg2 connections need an explicit cursor for ``execute`` and
    use ``%s`` placeholders instead of ``?``.
    """

    def __init__(self, connection):
        self._connection = connection

    @staticmethod
    def to_pyformat(sql):
        """Rewrite SQLite-style SQL for psycopg2.

        ``%`` is doubled because psycopg2 scans the query for
        placeholders whenever parameters are passed; ``?`` is then
        replaced by ``%s``.  Application SQL must not contain literal
        ``?`` or ``%`` characters.
        """
        return sql.replace("%", "%%").replace("?", "%s")

    def execute(self, sql, params=()):
        cursor = self._connection.cursor()
        cursor.execute(self.to_pyformat(sql), params)
        return cursor

    def executescript(self, script):
        cursor = self._connection.cursor()
        for statement in script.split(";"):
            if statement.strip():
                cursor.execute(statement)
        cursor.close()

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()

    def __getattr__(self, name):
        return getattr(self._connection, name)


def _pg_schema():
    return (
        SCHEMA
        .replace(
            "CREATE TABLE IF NOT EXISTS User",
            'CREATE TABLE IF NOT EXISTS "User"',
        )
        .replace("REFERENCES User(id)", 'REFERENCES "User"(id)')
        .replace(
            "INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY"
        )
    )


def insert_returning_id(conn, sql, params):
    """Run an INSERT and return the generated primary key."""
    if isinstance(conn, PgDbProxy):
        cursor = conn.execute(
            sql.rstrip().rstrip(";") + " RETURNING id", params
        )
        return cursor.fetchone()["id"]
    return conn.execute(sql, params).lastrowid


def integrity_error_types():
    """Constraint-violation exception classes for the active drivers."""
    errors = [sqlite3.IntegrityError]
    try:
        import psycopg2
    except ImportError:
        return tuple(errors)
    errors.append(psycopg2.IntegrityError)
    return tuple(errors)


def _init_db_postgres(connection):
    connection.executescript(_pg_schema())
    connection.execute(
        'ALTER TABLE "User" ADD COLUMN IF NOT EXISTS'
        " display_name VARCHAR(64)"
    )
    connection.execute(
        'ALTER TABLE "User" ADD COLUMN IF NOT EXISTS bio VARCHAR(255)'
    )
    connection.execute(
        "ALTER TABLE Item ADD COLUMN IF NOT EXISTS region VARCHAR(64)"
    )
    for col in ("province", "city", "district", "street"):
        connection.execute(
            f'ALTER TABLE Item ADD COLUMN IF NOT EXISTS {col} VARCHAR(64)'
        )
    connection.commit()


def _normalize_item_image_urls(connection):
    """Make legacy relative upload URLs root-relative (idempotent).

    Uploads used to be stored as ``uploads/<name>``; they are served
    at ``/uploads/<name>`` now, so the leading slash is added on
    startup.  ``||`` is standard SQL on both SQLite and PostgreSQL.
    """
    connection.execute(
        "UPDATE ItemImage SET url = '/' || url"
        " WHERE url LIKE 'uploads/%'"
    )


def init_db(connection):
    if isinstance(connection, PgDbProxy):
        _init_db_postgres(connection)
    else:
        connection.executescript(SCHEMA)
        _ensure_user_profile_columns(connection)
        _ensure_request_offered_item_column(connection)
        _ensure_item_region_column(connection)
        _ensure_item_admin_division_columns(connection)
        _ensure_item_admin_division_indexes(connection)
        connection.commit()
    _ensure_default_category(connection)
    _normalize_item_image_urls(connection)
    connection.commit()


def get_db():
    if "db" not in g:
        database = current_app.config["DATABASE"]
        if database == ":memory:":
            connection = current_app.config.setdefault(
                "_db_conn", sqlite3.connect(":memory:")
            )
        elif is_postgres_database(database):
            import psycopg2
            from psycopg2.extras import DictCursor

            raw = psycopg2.connect(database, cursor_factory=DictCursor)
            connection = PgDbProxy(raw)
        else:
            connection = sqlite3.connect(database)
        connection.row_factory = sqlite3.Row
        g.db = connection
    return g.db


def close_db(exception=None):
    """Close the per-request connection when the context ends.

    The shared ``:memory:`` connection used by tests is kept open.
    """
    connection = g.pop("db", None)
    if connection is None:
        return
    if current_app.config.get("_db_conn") is connection:
        return
    connection.close()


def init_db_for_app(app):
    with app.app_context():
        init_db(get_db())
