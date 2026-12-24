from flask import Blueprint, g, jsonify, request

from .auth import token_required
from .db import get_db
from .errors import APIError
from .notifications import notify
from .utils import json_body, parse_int_arg, require_str


def _notify(recipient_id, event_type, content,
            related_type, related_id):
    # 匿名访客没有 actor，不发通知
    actor = g.get("current_user")
    if actor is not None:
        notify(
            recipient_id, actor["id"], event_type, content,
            related_type, related_id,
        )


trades_bp = Blueprint(
    "trades", __name__, url_prefix="/api/trades"
)

TRADE_STATUSES = ("待处理", "已接受", "已完成", "已取消")
TRADE_ACTIONS = ("accept", "cancel")

# 每个状态允许的操作
STATUS_ACTIONS = {
    "待处理": ("accept", "cancel"),
    "已接受": ("complete", "cancel"),
    "已完成": (),
    "已取消": (),
}


def serialize_trade(row):
    return {
        "id": row["id"],
        "request_id": row["request_id"],
        "status": row["status"],
        "created_at": row["created_at"],
        "completed_at": row["completed_at"],
    }


def fetch_trade(conn, trade_id):
    return conn.execute(
        "SELECT * FROM Trade WHERE id = ?", (trade_id,)
    ).fetchone()


def fetch_trade_for_user(conn, trade_id):
    row = conn.execute(
        "SELECT t.*, r.from_user_id AS from_user_id,"
        " i.seller_id AS target_seller_id"
        " FROM Trade t"
        " JOIN ExchangeRequest r ON r.id = t.request_id"
        " JOIN Item i ON i.id = r.target_item_id"
        " WHERE t.id = ?", (trade_id,)
    ).fetchone()
    if row is None:
        raise APIError(404, "Trade not found")
    user_id = g.current_user["id"]
    if user_id not in (row["from_user_id"], row["target_seller_id"]):
        raise APIError(401, "Not a participant of this trade")
    return row


def complete_trade_for_user(trade_id):
    """Complete an accepted trade and take its items off the shelf.

    The trade status, the status of the target item and the offered
    item (if any), and the cancellation of every other pending
    request that involves those items are committed in one
    transaction; notifications are sent afterwards.
    """
    conn = get_db()
    row = fetch_trade(conn, trade_id)
    if row is None:
        raise APIError(404, "Trade not found")
    if row["status"] != "已接受":
        raise APIError(409, "Trade is not accepted")
    req = conn.execute(
        "SELECT * FROM ExchangeRequest WHERE id = ?",
        (row["request_id"],),
    ).fetchone()
    if req is None or req["status"] != "已接受":
        raise APIError(409, "Request is not accepted")
    item_ids = [req["target_item_id"]]
    offered_item_id = req["offered_item_id"]
    if offered_item_id is not None:
        offered = conn.execute(
            "SELECT status FROM Item WHERE id = ?",
            (offered_item_id,),
        ).fetchone()
        if offered is None or offered["status"] != "正常":
            raise APIError(409, "Offered item is no longer available")
        item_ids.append(offered_item_id)
    placeholders = ",".join("?" for _ in item_ids)
    stale_clause = (
        "status = '待处理' AND id != ?"
        " AND (target_item_id IN (%s)"
        " OR offered_item_id IN (%s))" % (placeholders, placeholders)
    )
    stale_params = [req["id"]] + item_ids + item_ids
    try:
        conn.execute(
            "UPDATE Trade SET status = '已完成',"
            " completed_at = CURRENT_TIMESTAMP WHERE id = ?",
            (trade_id,),
        )
        conn.execute(
            "UPDATE Item SET status = '已下架'"
            " WHERE id IN (%s) AND status = '正常'" % placeholders,
            item_ids,
        )
        stale = conn.execute(
            "SELECT id, from_user_id FROM ExchangeRequest"
            " WHERE " + stale_clause,
            stale_params,
        ).fetchall()
        conn.execute(
            "UPDATE ExchangeRequest SET status = '已取消'"
            " WHERE " + stale_clause,
            stale_params,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    row = fetch_trade(conn, trade_id)
    _notify(
        req["from_user_id"],
        "trade_completed",
        "您的交易已完成", "trade", trade_id,
    )
    for stale_req in stale:
        _notify(
            stale_req["from_user_id"],
            "request_cancelled",
            "您涉及的物品已成交，请求已自动取消",
            "request", stale_req["id"],
        )
    return row


def cancel_trade_for_user(trade_id):
    conn = get_db()
    row = fetch_trade(conn, trade_id)
    if row is None:
        raise APIError(404, "Trade not found")
    if row["status"] != "已接受":
        raise APIError(409, "Invalid state transition")
    conn.execute(
        "UPDATE Trade SET status = '已取消' WHERE id = ?",
        (trade_id,),
    )
    conn.commit()
    row = fetch_trade(conn, trade_id)
    req = conn.execute(
        "SELECT from_user_id FROM ExchangeRequest WHERE id = ?",
        (row["request_id"],),
    ).fetchone()
    if req is not None:
        _notify(
            req["from_user_id"],
            "trade_cancelled",
            "您的交易已取消", "trade", trade_id,
        )
    return row


@trades_bp.route("", methods=["GET"])
@token_required
def list_trades():
    args = request.args
    page = parse_int_arg(args, "page", 1, minimum=1)
    per_page = parse_int_arg(args, "per_page", 20, maximum=100)
    status = args.get("status")
    if status is not None and status not in TRADE_STATUSES:
        raise APIError(400, "Invalid status")
    conn = get_db()
    user_id = g.current_user["id"]
    clauses = [
        "(r.from_user_id = ? OR i.seller_id = ?)"
    ]
    params = [user_id, user_id]
    if status is not None:
        clauses.append("t.status = ?")
        params.append(status)
    where = " AND ".join(clauses)
    total = conn.execute(
        "SELECT COUNT(*) FROM Trade t"
        " JOIN ExchangeRequest r ON r.id = t.request_id"
        " JOIN Item i ON i.id = r.target_item_id"
        " WHERE " + where, params
    ).fetchone()[0]
    rows = conn.execute(
        "SELECT t.* FROM Trade t"
        " JOIN ExchangeRequest r ON r.id = t.request_id"
        " JOIN Item i ON i.id = r.target_item_id"
        " WHERE " + where
        + " ORDER BY t.created_at DESC, t.id DESC"
        + " LIMIT ? OFFSET ?",
        params + [per_page, (page - 1) * per_page],
    ).fetchall()
    data = [serialize_trade(row) for row in rows]
    return jsonify({
        "data": data,
        "page": page,
        "per_page": per_page,
        "total": total,
    })


@trades_bp.route("/<int:trade_id>", methods=["PATCH"])
@token_required
def update_trade(trade_id):
    data = json_body()
    action = require_str(data, "action")
    if action not in TRADE_ACTIONS:
        raise APIError(400, "Invalid action")
    conn = get_db()
    row = fetch_trade_for_user(conn, trade_id)
    if action == "cancel" and row["status"] == "已接受":
        # 已接受 -> 已取消 复用取消逻辑（含通知）
        row = cancel_trade_for_user(trade_id)
        return jsonify(serialize_trade(row))
    if row["status"] != "待处理":
        raise APIError(409, "Invalid state transition")
    if action == "accept":
        new_status = "已接受"
    else:
        new_status = "已取消"
    conn.execute(
        "UPDATE Trade SET status = ? WHERE id = ?",
        (new_status, trade_id),
    )
    conn.commit()
    row = fetch_trade(conn, trade_id)
    return jsonify(serialize_trade(row))


@trades_bp.route("/<int:trade_id>/complete", methods=["POST"])
@token_required
def complete_trade(trade_id):
    conn = get_db()
    fetch_trade_for_user(conn, trade_id)
    row = complete_trade_for_user(trade_id)
    return jsonify(serialize_trade(row))


@trades_bp.route("/<int:trade_id>/cancel", methods=["POST"])
@token_required
def cancel_trade(trade_id):
    conn = get_db()
    fetch_trade_for_user(conn, trade_id)
    row = cancel_trade_for_user(trade_id)
    return jsonify(serialize_trade(row))


@trades_bp.route("/<int:trade_id>/transitions", methods=["GET"])
@token_required
def trade_transitions(trade_id):
    conn = get_db()
    row = fetch_trade_for_user(conn, trade_id)
    return jsonify({
        "transitions": list(STATUS_ACTIONS[row["status"]]),
    })
