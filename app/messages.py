from flask import Blueprint, g, jsonify

from .auth import token_required
from .db import get_db, insert_returning_id
from .errors import APIError
from .utils import json_body

messages_bp = Blueprint(
    "messages", __name__, url_prefix="/api/requests"
)

MAX_CONTENT_LENGTH = 1000
MAX_REPLY_DEPTH = 10


def check_content(content):
    """A message body: a non-empty string of bounded length."""
    if not isinstance(content, str) or not content:
        raise APIError(
            400, "Field 'content' must be a non-empty string"
        )
    if len(content) > MAX_CONTENT_LENGTH:
        raise APIError(
            422, "content must be at most %d characters"
            % MAX_CONTENT_LENGTH
        )
    return content


def thread_participants(conn, request_id):
    """Return (request row, (requester id, seller id)).

    The seller is None when the target item no longer exists.
    """
    row = conn.execute(
        "SELECT * FROM ExchangeRequest WHERE id = ?", (request_id,)
    ).fetchone()
    if row is None:
        raise APIError(404, "Request not found")
    item = conn.execute(
        "SELECT seller_id FROM Item WHERE id = ?",
        (row["target_item_id"],),
    ).fetchone()
    seller_id = item["seller_id"] if item is not None else None
    return row, (row["from_user_id"], seller_id)


def require_participant(conn, request_id, user_id):
    row, participants = thread_participants(conn, request_id)
    if user_id not in participants:
        raise APIError(403, "Not a participant of this request")
    return row


def display_names(conn, user_ids):
    """display_name, else username, for each user id."""
    names = {}
    if not user_ids:
        return names
    placeholders = ",".join("?" for _ in user_ids)
    for row in conn.execute(
        'SELECT id, display_name, username FROM "User"'
        " WHERE id IN (%s)" % placeholders,
        list(user_ids),
    ):
        names[row["id"]] = (
            row["display_name"]
            if row["display_name"] is not None
            else row["username"]
        )
    return names


def serialize_message(row, sender_name):
    return {
        "id": row["id"],
        "request_id": row["request_id"],
        "sender_id": row["sender_id"],
        "sender_name": sender_name,
        "content": row["content"],
        "created_at": row["created_at"],
    }


def list_messages(request_id, user_id):
    conn = get_db()
    require_participant(conn, request_id, user_id)
    rows = conn.execute(
        "SELECT * FROM Message WHERE request_id = ?"
        " ORDER BY created_at ASC, id ASC",
        (request_id,),
    ).fetchall()
    names = display_names(conn, {row["sender_id"] for row in rows})
    return [
        serialize_message(row, names.get(row["sender_id"]))
        for row in rows
    ]


def post_message(request_id, user_id, content):
    """Append a message to a request's thread and notify the other side."""
    from .notifications import notify  # avoids an import cycle

    check_content(content)
    conn = get_db()
    require_participant(conn, request_id, user_id)
    message_id = insert_returning_id(
        conn,
        "INSERT INTO Message (request_id, sender_id, content)"
        " VALUES (?, ?, ?)",
        (request_id, user_id, content),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM Message WHERE id = ?", (message_id,)
    ).fetchone()
    _, participants = thread_participants(conn, request_id)
    for recipient_id in set(participants):
        if recipient_id is not None and recipient_id != user_id:
            notify(
                recipient_id, user_id, "message",
                "您收到一条新的协商消息", "request", request_id,
            )
    names = display_names(conn, [user_id])
    return serialize_message(row, names.get(user_id))


def request_id_for_notification(conn, row, depth=0):
    """The request a notification belongs to, or None.

    New notifications point at the request (or at its trade)
    directly; older ones are followed back to it.
    """
    related_type = row["related_type"]
    related_id = row["related_id"]
    if related_type == "request":
        found = conn.execute(
            "SELECT id FROM ExchangeRequest WHERE id = ?",
            (related_id,),
        ).fetchone()
        return found["id"] if found is not None else None
    if related_type == "trade":
        trade = conn.execute(
            "SELECT request_id FROM Trade WHERE id = ?", (related_id,)
        ).fetchone()
        return trade["request_id"] if trade is not None else None
    if related_type == "notification" and depth < MAX_REPLY_DEPTH:
        parent = conn.execute(
            "SELECT * FROM Notification WHERE id = ?", (related_id,)
        ).fetchone()
        if parent is None:
            return None
        return request_id_for_notification(conn, parent, depth + 1)
    if related_type == "item":
        # 历史 request_created 通知：actor 对该物品最近的一条请求
        found = conn.execute(
            "SELECT id FROM ExchangeRequest"
            " WHERE target_item_id = ? AND from_user_id = ?"
            " ORDER BY id DESC LIMIT 1",
            (related_id, row["actor_id"]),
        ).fetchone()
        return found["id"] if found is not None else None
    return None


def _ids_by_type(rows, related_type):
    return sorted({
        row["related_id"] for row in rows
        if row["related_type"] == related_type
    })


def request_ids_for_notifications(conn, rows):
    """The request id (or None) of each notification row.

    ``request`` / ``trade`` / ``item`` lookups are batched; only
    legacy reply chains are followed one by one.
    """
    request_ids = set()
    for related_type in ("request", "trade"):
        ids = _ids_by_type(rows, related_type)
        if ids:
            placeholders = ",".join("?" for _ in ids)
            for found in conn.execute(
                "SELECT id FROM ExchangeRequest WHERE id IN (%s)"
                % placeholders, ids
            ):
                request_ids.add(found["id"])
    trade_requests = {}
    trade_ids = _ids_by_type(rows, "trade")
    if trade_ids:
        placeholders = ",".join("?" for _ in trade_ids)
        for found in conn.execute(
            "SELECT id, request_id FROM Trade WHERE id IN (%s)"
            % placeholders, trade_ids
        ):
            trade_requests[found["id"]] = found["request_id"]
    legacy = {}
    item_ids = _ids_by_type(rows, "item")
    if item_ids:
        placeholders = ",".join("?" for _ in item_ids)
        for found in conn.execute(
            "SELECT id, target_item_id, from_user_id"
            " FROM ExchangeRequest WHERE target_item_id IN (%s)"
            " ORDER BY id" % placeholders, item_ids
        ):
            legacy[(found["target_item_id"], found["from_user_id"])] = (
                found["id"]
            )
    result = []
    for row in rows:
        related_type = row["related_type"]
        related_id = row["related_id"]
        if related_type == "request":
            result.append(
                related_id if related_id in request_ids else None
            )
        elif related_type == "trade":
            result.append(trade_requests.get(related_id))
        elif related_type == "item":
            result.append(legacy.get((related_id, row["actor_id"])))
        elif related_type == "notification":
            result.append(request_id_for_notification(conn, row))
        else:
            result.append(None)
    return result


@messages_bp.route("/<int:request_id>/messages", methods=["GET"])
@token_required
def get_messages(request_id):
    data = list_messages(request_id, g.current_user["id"])
    return jsonify({"data": data, "total": len(data)})


@messages_bp.route("/<int:request_id>/messages", methods=["POST"])
@token_required
def create_message(request_id):
    data = json_body()
    message = post_message(
        request_id, g.current_user["id"], data.get("content")
    )
    return jsonify(message), 201
