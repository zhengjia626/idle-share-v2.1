from flask import Blueprint, g, jsonify, request

from .auth import token_required
from .notifications import notify
from .db import get_db, insert_returning_id
from .errors import APIError
from .utils import json_body, parse_int_arg, require_str

requests_bp = Blueprint(
    "requests", __name__, url_prefix="/api/requests"
)

REQUEST_STATUSES = ("待处理", "已接受", "已拒绝", "已取消")
TRADE_METHODS = ("自提", "邮寄", "线下交换")
REQUEST_TYPES = ("交换", "成交")


def _notify(recipient_id, event_type, content,
            related_type, related_id):
    # 匿名访客没有 actor，不发通知
    actor = g.get("current_user")
    if actor is not None:
        notify(
            recipient_id, actor["id"], event_type, content,
            related_type, related_id,
        )


def serialize_request(row):
    return {
        "id": row["id"],
        "from_user_id": row["from_user_id"],
        "target_item_id": row["target_item_id"],
        "offered_item_id": row["offered_item_id"],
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


def get_pending_request_for_requester(conn, request_id, user_id):
    """Pending request that the given user initiated."""
    row = fetch_request(conn, request_id)
    if row is None:
        raise APIError(404, "Request not found")
    if row["from_user_id"] != user_id:
        raise APIError(403, "Only the requester can change this request")
    if row["status"] != "待处理":
        raise APIError(409, "Request is not pending")
    return row


def get_pending_request_for_seller(conn, request_id, user_id):
    """Pending request on an item published by the given user."""
    row = fetch_request(conn, request_id)
    if row is None:
        raise APIError(404, "Request not found")
    item = conn.execute(
        "SELECT seller_id FROM Item WHERE id = ?",
        (row["target_item_id"],),
    ).fetchone()
    if item is None or item["seller_id"] != user_id:
        raise APIError(
            403, "Only the item owner can respond to this request"
        )
    if row["status"] != "待处理":
        raise APIError(409, "Request is not pending")
    return row


def check_offered_item(conn, user_id, offered_item_id, target_item_id):
    """Validate the item a swap request offers.

    It must exist, belong to the requester, still be active and
    differ from the target item.
    """
    if offered_item_id is None:
        raise APIError(
            400, "offered_item_id is required for swap requests"
        )
    if offered_item_id == target_item_id:
        raise APIError(
            400, "offered_item_id must differ from target_item_id"
        )
    offered = conn.execute(
        "SELECT * FROM Item WHERE id = ?", (offered_item_id,)
    ).fetchone()
    if offered is None:
        raise APIError(404, "Offered item not found")
    if offered["seller_id"] != user_id:
        raise APIError(403, "Offered item is not yours")
    if offered["status"] != "正常":
        raise APIError(409, "Offered item is not available")
    return offered


def create_request_for_user(
    user_id, target_item_id, request_type, trade_method,
    offered_item_id=None
):
    conn = get_db()
    if request_type != "交换" and offered_item_id is not None:
        raise APIError(
            400, "offered_item_id is only allowed for swap requests"
        )
    item = conn.execute(
        "SELECT * FROM Item WHERE id = ?", (target_item_id,)
    ).fetchone()
    if item is None or item["status"] != "正常":
        raise APIError(404, "Item not found")
    if request_type == "交换":
        check_offered_item(
            conn, user_id, offered_item_id, target_item_id
        )
    duplicate = conn.execute(
        "SELECT 1 FROM ExchangeRequest"
        " WHERE from_user_id = ? AND target_item_id = ?"
        " AND status = '待处理'",
        (user_id, target_item_id),
    ).fetchone()
    if duplicate is not None:
        raise APIError(409, "A pending request already exists")
    request_id = insert_returning_id(
        conn,
        "INSERT INTO ExchangeRequest (from_user_id, target_item_id,"
        " offered_item_id, request_type, trade_method, status)"
        " VALUES (?, ?, ?, ?, ?, '待处理')",
        (user_id, target_item_id, offered_item_id,
         request_type, trade_method),
    )
    conn.commit()
    row = fetch_request(conn, request_id)
    item = conn.execute(
        "SELECT seller_id FROM Item WHERE id = ?",
        (target_item_id,),
    ).fetchone()
    if item is not None:
        _notify(
            item["seller_id"],
            "request_created",
            "您收到一条新的%s请求" % (
                "交换" if request_type == "交换" else "直接申领"
            ),
            "item", target_item_id,
        )
    return row


def _ensure_offer_available(conn, row):
    """A swap's offered item must still be on the shelf.

    Requests created before offered_item_id existed keep NULL and
    are accepted as they are.
    """
    offered_item_id = row["offered_item_id"]
    if offered_item_id is None:
        return
    offered = conn.execute(
        "SELECT status FROM Item WHERE id = ?", (offered_item_id,)
    ).fetchone()
    if offered is None or offered["status"] != "正常":
        raise APIError(409, "Offered item is no longer available")


def set_request_status(request_id, new_status, user_id):
    """Move a pending request to a new status on behalf of a user.

    Accepting and rejecting are reserved for the owner of the target
    item; cancelling is reserved for the user who initiated the
    request.  The role check runs before the state check.  Accepting
    re-checks the offered item and commits the request status and
    the trade creation in one transaction.
    """
    conn = get_db()
    if new_status == "已取消":
        row = get_pending_request_for_requester(
            conn, request_id, user_id
        )
    else:
        row = get_pending_request_for_seller(conn, request_id, user_id)
    try:
        if new_status == "已接受":
            _ensure_offer_available(conn, row)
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
    except Exception:
        conn.rollback()
        raise
    row = fetch_request(conn, request_id)
    if new_status in ("已接受", "已拒绝"):
        _notify(
            row["from_user_id"],
            "request_accepted" if new_status == "已接受"
            else "request_rejected",
            "您的请求已被%s" % (
                "接受" if new_status == "已接受" else "拒绝"
            ),
            "request", request_id,
        )
    elif new_status == "已取消":
        item = conn.execute(
            "SELECT seller_id FROM Item WHERE id = ?",
            (row["target_item_id"],),
        ).fetchone()
        if item is not None:
            _notify(
                item["seller_id"],
                "request_cancelled",
                "您的请求已被取消",
                "request", request_id,
            )
    return row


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
    offered_item_id = data.get("offered_item_id")
    if offered_item_id is not None and (
        isinstance(offered_item_id, bool)
        or not isinstance(offered_item_id, int)
        or offered_item_id < 1
    ):
        raise APIError(
            400,
            "Field 'offered_item_id' must be a positive integer",
        )
    row = create_request_for_user(
        g.current_user["id"], target_item_id, request_type,
        trade_method, offered_item_id,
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
    row = get_pending_request_for_requester(
        conn, request_id, g.current_user["id"]
    )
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
    row = set_request_status(
        request_id, new_status, g.current_user["id"]
    )
    return jsonify(serialize_request(row))


@requests_bp.route("/<int:request_id>/cancel", methods=["POST"])
@token_required
def cancel_request(request_id):
    row = set_request_status(
        request_id, "已取消", g.current_user["id"]
    )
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
