from flask import Blueprint, abort, g, redirect, render_template, request

from .auth import hash_password, login_user, register_user
from .db import get_db
from .errors import APIError
from .items import TRADE_METHODS, insert_new_item, serialize_item
from .requests import serialize_request
from .trade import serialize_trade

web_bp = Blueprint("web", __name__)


def get_guest_user_id():
    conn = get_db()
    row = conn.execute(
        "SELECT id FROM User WHERE username = 'guest'"
    ).fetchone()
    if row is not None:
        return row["id"]
    password = hash_password("guest")
    cursor = conn.execute(
        "INSERT INTO User (username, email, password)"
        " VALUES ('guest', 'guest@example.com', ?)",
        (password,),
    )
    conn.commit()
    return cursor.lastrowid


def current_user_id():
    if "current_user" in g:
        return g.current_user["id"]
    return get_guest_user_id()


@web_bp.route("/", methods=["GET"])
def index():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM Item WHERE status = '正常'"
        " ORDER BY created_at DESC, id DESC"
    ).fetchall()
    items = []
    for row in rows:
        data = serialize_item(conn, row)
        cat = conn.execute(
            "SELECT name FROM Category WHERE id = ?",
            (row["category_id"],),
        ).fetchone()
        data["category_name"] = cat["name"] if cat is not None else ""
        items.append(data)
    return render_template("index.html", items=items)


@web_bp.route("/items/<int:item_id>", methods=["GET"])
def item_detail(item_id):
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM Item WHERE id = ? AND status = '正常'",
        (item_id,),
    ).fetchone()
    if row is None:
        abort(404)
    data = serialize_item(conn, row)
    cat = conn.execute(
        "SELECT name FROM Category WHERE id = ?",
        (row["category_id"],),
    ).fetchone()
    data["category_name"] = cat["name"] if cat is not None else ""
    return render_template("item_detail.html", item=data)


@web_bp.route("/items/new", methods=["GET"])
def new_item_page():
    conn = get_db()
    rows = conn.execute(
        "SELECT name FROM Category ORDER BY id"
    ).fetchall()
    categories = [row["name"] for row in rows]
    return render_template("item_new.html", categories=categories)


@web_bp.route("/items/new", methods=["POST"])
def create_item_page():
    data = {
        "name": request.form.get("name", ""),
        "category": request.form.get("category", ""),
        "trade_method": request.form.get("trade_method", ""),
    }
    description = request.form.get("description")
    if description:
        data["description"] = description
    if not data["name"]:
        raise APIError(400, "Missing required field 'name'")
    if data["trade_method"] not in TRADE_METHODS:
        raise APIError(400, "Invalid trade_method")
    item = insert_new_item(data, current_user_id())
    return redirect("/items/%d" % item["id"])


@web_bp.route("/login", methods=["GET"])
def login_page():
    return render_template("login.html")


@web_bp.route("/login", methods=["POST"])
def login_submit():
    username = request.form.get("username")
    password = request.form.get("password")
    if not username or not password:
        raise APIError(400, "Missing username or password")
    token, user = login_user(username, password)
    return redirect("/")


@web_bp.route("/register", methods=["GET"])
def register_page():
    return render_template("register.html")


@web_bp.route("/register", methods=["POST"])
def register_submit():
    username = request.form.get("username")
    email = request.form.get("email")
    password = request.form.get("password")
    if not username or not email or not password:
        raise APIError(400, "Missing required fields")
    register_user(username, email, password)
    return redirect("/")


@web_bp.route("/requests", methods=["GET"])
def requests_page():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM ExchangeRequest"
        " ORDER BY created_at DESC, id DESC"
    ).fetchall()
    data = [serialize_request(row) for row in rows]
    return render_template("requests.html", requests=data)


@web_bp.route("/trades", methods=["GET"])
def trades_page():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM Trade ORDER BY created_at DESC, id DESC"
    ).fetchall()
    data = [serialize_trade(row) for row in rows]
    return render_template("trades.html", trades=data)
