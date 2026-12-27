from flask import Blueprint, g, jsonify

from .auth import token_required
from .db import get_db
from .errors import APIError
from .messages import post_message, request_id_for_notification
from .utils import json_body

notifications_bp = Blueprint(
    "notifications", __name__, url_prefix="/api/notifications"
)


def serialize_notification(row):
    return {
        "id": row["id"],
        "recipient_id": row["recipient_id"],
        "actor_id": row["actor_id"],
        "event_type": row["event_type"],
        "content": row["content"],
        "related_type": row["related_type"],
        "related_id": row["related_id"],
        "is_read": row["is_read"],
        "created_at": row["created_at"],
    }


def fetch_notification(conn, notification_id):
    return conn.execute(
        "SELECT * FROM Notification WHERE id = ?", (notification_id,)
    ).fetchone()


def list_notifications_for(user_id):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM Notification WHERE recipient_id = ?"
        " ORDER BY created_at DESC, id DESC", (user_id,)
    ).fetchall()
    return [serialize_notification(row) for row in rows]


def count_unread_for(user_id):
    """Return the number of unread notifications for the given user."""
    conn = get_db()
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM Notification"
        " WHERE recipient_id = ? AND is_read = 0",
        (user_id,),
    ).fetchone()
    return row["c"] if row is not None else 0


def mark_notification_read(notification_id):
    conn = get_db()
    conn.execute(
        "UPDATE Notification SET is_read = 1 WHERE id = ?",
        (notification_id,),
    )
    conn.commit()
    row = fetch_notification(conn, notification_id)
    if row is None:
        raise APIError(404, "Notification not found")
    return serialize_notification(row)


def reply_to_notification(notification_id, content, user_id):
    """Reply inside the thread of the request a notification is about.

    The replier must be the recipient of the notification and a
    participant of that request; the message is appended to the
    thread and the other side is notified.
    """
    conn = get_db()
    row = fetch_notification(conn, notification_id)
    if row is None:
        raise APIError(404, "Notification not found")
    if row["recipient_id"] != user_id:
        raise APIError(403, "Not the recipient of this notification")
    request_id = request_id_for_notification(conn, row)
    if request_id is None:
        raise APIError(404, "Notification has no request context")
    return post_message(request_id, user_id, content)


def notify(recipient_id, actor_id, event_type, content,
           related_type, related_id):
    conn = None
    try:
        conn = get_db()
        conn.execute(
            "INSERT INTO Notification (recipient_id, actor_id,"
            " event_type, content, related_type, related_id, is_read)"
            " VALUES (?, ?, ?, ?, ?, ?, 0)",
            (recipient_id, actor_id, event_type, content,
             related_type, related_id),
        )
        conn.commit()
    except Exception:
        # Keep the main flow alive, but leave the connection usable
        # (PostgreSQL aborts the transaction on a failed statement).
        if conn is not None:
            conn.rollback()


@notifications_bp.route("", methods=["GET"])
@token_required
def list_notifications():
    user = g.current_user
    data = list_notifications_for(user["id"])
    return jsonify({"data": data, "total": len(data)})


@notifications_bp.route("/<int:nid>/read", methods=["PATCH"])
@token_required
def mark_read(nid):
    conn = get_db()
    row = fetch_notification(conn, nid)
    if row is None:
        raise APIError(404, "Notification not found")
    if row["recipient_id"] != g.current_user["id"]:
        raise APIError(403, "Not the recipient of this notification")
    data = mark_notification_read(nid)
    return jsonify(data)


@notifications_bp.route("/<int:nid>/reply", methods=["POST"])
@token_required
def reply(nid):
    data = json_body()
    message = reply_to_notification(
        nid, data.get("content"), g.current_user["id"]
    )
    return jsonify(message), 201
