from flask import Blueprint, g, jsonify

from .auth import token_required
from .db import get_db, insert_returning_id, integrity_error_types
from .errors import APIError
from .utils import json_body

reviews_bp = Blueprint("reviews", __name__, url_prefix="/api")

INTEGRITY_ERRORS = integrity_error_types()


def fetch_trade(conn, trade_id):
    return conn.execute(
        "SELECT * FROM Trade WHERE id = ?", (trade_id,)
    ).fetchone()


def get_trade_participants(conn, trade_id):
    trade = fetch_trade(conn, trade_id)
    if trade is None:
        raise APIError(404, "Trade not found")
    req = conn.execute(
        "SELECT from_user_id, target_item_id FROM ExchangeRequest"
        " WHERE id = ?", (trade["request_id"],)
    ).fetchone()
    if req is None:
        raise APIError(404, "Request not found")
    item = conn.execute(
        "SELECT seller_id FROM Item WHERE id = ?",
        (req["target_item_id"],),
    ).fetchone()
    if item is None:
        raise APIError(404, "Item not found")
    return (req["from_user_id"], item["seller_id"])


def user_display_name(conn, user_id):
    row = conn.execute(
        "SELECT display_name, username FROM \"User\" WHERE id = ?",
        (user_id,),
    ).fetchone()
    if row is None:
        return None
    if row["display_name"] is not None:
        return row["display_name"]
    return row["username"]


def serialize_review(row, reviewee_name):
    return {
        "id": row["id"],
        "trade_id": row["trade_id"],
        "reviewer_id": row["reviewer_id"],
        "reviewee_id": row["reviewee_id"],
        "rating": row["rating"],
        "comment": row["comment"],
        "created_at": row["created_at"],
        "reviewee_name": reviewee_name,
    }


def list_review_summary(row, reviewer_name):
    return {
        "id": row["id"],
        "trade_id": row["trade_id"],
        "rating": row["rating"],
        "comment": row["comment"],
        "created_at": row["created_at"],
        "reviewer_name": reviewer_name,
    }


@reviews_bp.route("/trades/<int:trade_id>/reviews", methods=["POST"])
@token_required
def create_review(trade_id):
    data = json_body()
    rating = data.get("rating")
    if isinstance(rating, bool) or not isinstance(rating, int):
        raise APIError(422, "rating must be an integer")
    if not 1 <= rating <= 5:
        raise APIError(422, "rating must be between 1 and 5")
    comment = data.get("comment")
    if comment is not None and not isinstance(comment, str):
        raise APIError(422, "comment must be a string or null")
    conn = get_db()
    trade = fetch_trade(conn, trade_id)
    if trade is None:
        raise APIError(404, "Trade not found")
    if trade["status"] != "已完成":
        raise APIError(409, "Trade must be completed before review")
    participants = get_trade_participants(conn, trade_id)
    uid = g.current_user["id"]
    if uid not in participants:
        raise APIError(403, "Not a participant of this trade")
    if uid == participants[0]:
        reviewee_id = participants[1]
    else:
        reviewee_id = participants[0]
    if uid == reviewee_id:
        raise APIError(400, "Cannot review yourself")
    try:
        review_id = insert_returning_id(
            conn,
            "INSERT INTO Review (trade_id, reviewer_id, reviewee_id,"
            " rating, comment) VALUES (?, ?, ?, ?, ?)",
            (trade_id, uid, reviewee_id, rating, comment),
        )
        conn.commit()
    except INTEGRITY_ERRORS:
        conn.rollback()
        raise APIError(409, "Duplicate review for this trade")
    row = conn.execute(
        "SELECT * FROM Review WHERE id = ?", (review_id,)
    ).fetchone()
    reviewee_name = user_display_name(conn, reviewee_id)
    return jsonify(serialize_review(row, reviewee_name)), 201


@reviews_bp.route("/users/<int:user_id>/reviews", methods=["GET"])
def list_user_reviews(user_id):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM Review WHERE reviewee_id = ?"
        " ORDER BY created_at DESC, id DESC",
        (user_id,),
    ).fetchall()
    reviewer_ids = sorted({row["reviewer_id"] for row in rows})
    display_names = {}
    if reviewer_ids:
        placeholders = ",".join("?" for _ in reviewer_ids)
        user_rows = conn.execute(
            "SELECT id, display_name, username FROM \"User\""
            " WHERE id IN (%s)" % placeholders,
            reviewer_ids,
        ).fetchall()
        for row in user_rows:
            display_names[row["id"]] = (
                row["display_name"]
                if row["display_name"] is not None
                else row["username"]
            )
    data = []
    for row in rows:
        data.append(list_review_summary(
            row, display_names.get(row["reviewer_id"])
        ))
    return jsonify({"data": data, "total": len(data)})


@reviews_bp.route("/users/<int:user_id>/trust", methods=["GET"])
def get_user_trust(user_id):
    conn = get_db()
    rows = conn.execute(
        "SELECT rating FROM Review WHERE reviewee_id = ?",
        (user_id,),
    ).fetchall()
    count = len(rows)
    if count == 0:
        avg = None
    else:
        avg = round(sum(r["rating"] for r in rows) / count, 1)
    return jsonify({
        "user_id": user_id,
        "avg_rating": avg,
        "review_count": count,
    })
