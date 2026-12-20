from flask import Blueprint, g, jsonify, request

from .auth import token_required
from .db import get_db
from .errors import APIError
from .utils import json_body, parse_int_arg, require_str

requests_bp = Blueprint(
    "requests", __name__, url_prefix="/api/requests"
)

REQUEST_STATUSES = ("待处理", "已接受", "已拒绝", "已取消")
TRADE_METHODS = ("自提", "邮寄", "线下交换")
REQUEST_TYPES = ("交换", "成交")


def serialize_request(row):
    return {
        "id": row["id"],
        "from_user_id": row["from_user_id"],
        "target_item_id": row["target_item_id"],
        "request_type": row["request_type"],
        "trade_method": row["trade_method"],
        "status": row["status"],
        "created_at": row["created_at"],
    }


def require_int_field(data, field):
    if field not in data:
        raise APIError(400, "Missing required field '%s'" % field)
    value = data[field]
    if isinstance(value, bool) or not isinstance(value, int):
        raise APIError(400, "Field '%s' must be an integer" % field)
    if value < 1:
        raise APIError(400, "Field '%s' must be positive" % field)
    return value


def fetch_request(conn, request_id):
    return conn.execute(
        "SELECT * FROM ExchangeRequest WHERE id = ?", (request_id,)
    ).fetchone()


def get_pending_request(conn, request_id):
    row = fetch_request(conn, request_id)
    if row is None:
        raise APIError(404, "Request not found")
    if row["status"] != "待处理":
        raise APIError(409, "Request is not pending")
    return row


def create_request_for_user(
    user_id, target_item_id, request_type, trade_method
):
    conn = get_db()
    item = conn.execute(
        "SELECT * FROM Item WHERE id = ?", (target_item_id,)
    ).fetchone()
    if item is None or item["status"] != "正常":
        raise APIError(404, "Item not found")
    duplicate = conn.execute(
        "SELECT 1 FROM ExchangeRequest"
        " WHERE from_user_id = ? AND target_item_id = ?"
        " AND status = '待处理'",
        (user_id, target_item_id),
    ).fetchone()
    if duplicate is not None:
        raise APIError(409, "A pending request already exists")
    cursor = conn.execute(
        "INSERT INTO ExchangeRequest (from_user_id, target_item_id,"
        " request_type, trade_method, status)"
        " VALUES (?, ?, ?, ?, '待处理')",
        (user_id, target_item_id, request_type, trade_method),
    )
    conn.commit()
    return fetch_request(conn, cursor.lastrowid)


def set_request_status(request_id, new_status):
    conn = get_db()
    get_pending_request(conn, request_id)
    conn.execute(
        "UPDATE ExchangeRequest SET status = ? WHERE id = ?",
        (new_status, request_id),
    )
    if new_status == "已接受":
        exists = conn.execute(
            "SELECT 1 FROM Trade WHERE request_id = ?",
            (request_id,),
        ).fetchone()
        if exists is None:
            conn.execute(
                "INSERT INTO Trade (request_id, status)"
                " VALUES (?, '待处理')", (request_id,)
            )
    conn.commit()
    return fetch_request(conn, request_id)


@requests_bp.route("", methods=["POST"])
@token_required
def create_request():
    data = json_body()
    target_item_id = require_int_field(data, "target_item_id")
    request_type = require_str(data, "request_type")
    if request_type not in REQUEST_TYPES:
        raise APIError(400, "Invalid request_type")
    trade_method = require_str(data, "trade_method")
    if trade_method not in TRADE_METHODS:
        raise APIError(400, "Invalid trade_method")
    row = create_request_for_user(
        g.current_user["id"], target_item_id, request_type, trade_method
    )
    return jsonify(serialize_request(row)), 201


@requests_bp.route("/<int:request_id>", methods=["PATCH"])
@token_required
def update_request(request_id):
    data = json_body()
    trade_method = require_str(data, "trade_method")
    if trade_method not in TRADE_METHODS:
        raise APIError(400, "Invalid trade_method")
    conn = get_db()
    row = get_pending_request(conn, request_id)
    conn.execute(
        "UPDATE ExchangeRequest SET trade_method = ? WHERE id = ?",
        (trade_method, request_id),
    )
    conn.commit()
    row = fetch_request(conn, request_id)
    return jsonify(serialize_request(row))


@requests_bp.route("/<int:request_id>/respond", methods=["POST"])
@token_required
def respond_request(request_id):
    data = json_body()
    respond = require_str(data, "respond")
    if respond not in ("accept", "reject"):
        raise APIError(400, "Invalid respond value")
    new_status = "已接受" if respond == "accept" else "已拒绝"
    row = set_request_status(request_id, new_status)
    return jsonify(serialize_request(row))


@requests_bp.route("/<int:request_id>/cancel", methods=["POST"])
@token_required
def cancel_request(request_id):
    row = set_request_status(request_id, "已取消")
    return jsonify(serialize_request(row))


@requests_bp.route("", methods=["GET"])
@token_required
def list_requests():
    args = request.args
    page = parse_int_arg(args, "page", 1, minimum=1)
    per_page = parse_int_arg(args, "per_page", 20, maximum=100)
    status = args.get("status")
    if status is not None and status not in REQUEST_STATUSES:
        raise APIError(400, "Invalid status")
    conn = get_db()
    user_id = g.current_user["id"]
    clauses = [
        "(from_user_id = ? OR target_item_id IN"
        " (SELECT id FROM Item WHERE seller_id = ?))"
    ]
    params = [user_id, user_id]
    if status is not None:
        clauses.append("status = ?")
        params.append(status)
    where = " AND ".join(clauses)
    total = conn.execute(
        "SELECT COUNT(*) FROM ExchangeRequest WHERE " + where, params
    ).fetchone()[0]
    rows = conn.execute(
        "SELECT * FROM ExchangeRequest WHERE " + where
        + " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
        params + [per_page, (page - 1) * per_page],
    ).fetchall()
    data = [serialize_request(row) for row in rows]
    return jsonify({
        "data": data,
        "page": page,
        "per_page": per_page,
        "total": total,
    })
