from flask import Blueprint, g, jsonify

from .auth import token_required
from .db import get_db
from .errors import APIError
from .items import serialize_items
from .requests import serialize_request
from .trade import serialize_trade
from .utils import json_body, row_to_dict

me_bp = Blueprint("me", __name__, url_prefix="/api/me")

DISPLAY_NAME_MAX = 64
BIO_MAX = 255


def serialize_user(row):
    data = row_to_dict(row)
    data.pop("password", None)
    return data


def fetch_user(conn, user_id):
    return conn.execute(
        "SELECT * FROM \"User\" WHERE id = ?", (user_id,)
    ).fetchone()


def update_profile(user_id, data):
    conn = get_db()
    updates = {}
    if "display_name" in data:
        value = data["display_name"]
        if value is not None and not isinstance(value, str):
            raise APIError(422, "display_name must be a string or null")
        if value is not None and len(value) > DISPLAY_NAME_MAX:
            raise APIError(
                422, "display_name must be at most %d characters"
                % DISPLAY_NAME_MAX
            )
        updates["display_name"] = value
    if "bio" in data:
        value = data["bio"]
        if value is not None and not isinstance(value, str):
            raise APIError(422, "bio must be a string or null")
        if value is not None and len(value) > BIO_MAX:
            raise APIError(
                422, "bio must be at most %d characters" % BIO_MAX
            )
        updates["bio"] = value
    if updates:
        assignments = ", ".join(
            "%s = ?" % key for key in updates
        )
        params = list(updates.values()) + [user_id]
        conn.execute(
            "UPDATE \"User\" SET %s WHERE id = ?" % assignments, params
        )
        conn.commit()
    row = fetch_user(conn, user_id)
    return serialize_user(row)


def get_me_summary(conn, user_id):
    items = conn.execute(
        "SELECT * FROM Item WHERE seller_id = ?"
        " ORDER BY created_at DESC, id DESC",
        (user_id,),
    ).fetchall()
    item_data = serialize_items(conn, items)
    requests = conn.execute(
        "SELECT * FROM ExchangeRequest WHERE from_user_id = ?"
        " ORDER BY created_at DESC, id DESC",
        (user_id,),
    ).fetchall()
    request_data = [serialize_request(row) for row in requests]
    trades = conn.execute(
        "SELECT t.* FROM Trade t"
        " JOIN ExchangeRequest r ON r.id = t.request_id"
        " JOIN Item i ON i.id = r.target_item_id"
        " WHERE r.from_user_id = ? OR i.seller_id = ?"
        " ORDER BY t.created_at DESC, t.id DESC",
        (user_id, user_id),
    ).fetchall()
    trade_data = [serialize_trade(row) for row in trades]
    return {
        "items": item_data,
        "requests": request_data,
        "trades": trade_data,
    }


@me_bp.route("", methods=["GET"])
@token_required
def get_me():
    user_id = g.current_user["id"]
    conn = get_db()
    row = fetch_user(conn, user_id)
    return jsonify(serialize_user(row))


@me_bp.route("", methods=["PATCH"])
@token_required
def update_me():
    data = json_body()
    user_id = g.current_user["id"]
    user = update_profile(user_id, data)
    return jsonify(user)


@me_bp.route("/users/<int:user_id>/me", methods=["GET"])
@token_required
def get_user_me(user_id):
    conn = get_db()
    return jsonify(get_me_summary(conn, user_id))


@me_bp.route("/summary", methods=["GET"])
@token_required
def get_me_summary_endpoint():
    user_id = g.current_user["id"]
    conn = get_db()
    summary = get_me_summary(conn, user_id)
    return jsonify(summary)
