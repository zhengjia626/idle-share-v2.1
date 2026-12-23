from flask import Blueprint, g, jsonify

from .auth import token_required
from .db import get_db, insert_returning_id
from .errors import APIError
from .utils import json_body, require_str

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


def reply_to_notification(notification_id, content):
    conn = get_db()
    row = fetch_notification(conn, notification_id)
    if row is None:
        raise APIError(404, "Notification not found")
    actor_id = row["actor_id"]
    new_id = insert_returning_id(
        conn,
        "INSERT INTO Notification (recipient_id, actor_id, event_type,"
        " content, related_type, related_id, is_read)"
        " VALUES (?, ?, 'reply', ?, 'notification', ?, 0)",
        (actor_id, g.current_user["id"], content, notification_id),
    )
    conn.commit()
    new_row = fetch_notification(conn, new_id)
    return serialize_notification(new_row)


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
    content = require_str(data, "content")
    new = reply_to_notification(nid, content)
    return jsonify(new), 201
