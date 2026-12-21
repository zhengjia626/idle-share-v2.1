from flask import Blueprint, g, jsonify, request

from .auth import token_required
from .db import get_db
from .errors import APIError
from .utils import json_body, parse_int_arg, require_str, row_to_dict

item_bp = Blueprint("items", __name__, url_prefix="/api/items")

TRADE_METHODS = ("自提", "邮寄", "线下交换")


def serialize_item(conn, item):
    data = row_to_dict(item)
    category_row = conn.execute(
        "SELECT name FROM Category WHERE id = ?",
        (item["category_id"],),
    ).fetchone()
    if category_row is not None:
        data["category"] = category_row["name"]
    data["images"] = [
        row["url"]
        for row in conn.execute(
            "SELECT url FROM ItemImage WHERE item_id = ? ORDER BY id",
            (item["id"],),
        )
    ]
    return data


def valid_image_url(url):
    if not isinstance(url, str):
        return False
    lowered = url.lower()
    return lowered.endswith(".jpg") or lowered.endswith(".png")


def insert_new_item(data, seller_id):
    conn = get_db()
    category_row = conn.execute(
        "SELECT id FROM Category WHERE name = ?", (data["category"],)
    ).fetchone()
    if category_row is None:
        raise APIError(400, "Category not found")
    cursor = conn.execute(
        "INSERT INTO Item (seller_id, category_id, name, description,"
        " trade_method, status)"
        " VALUES (?, ?, ?, ?, ?, '正常')",
        (seller_id, category_row["id"], data["name"],
         data.get("description"), data["trade_method"]),
    )
    item_id = cursor.lastrowid
    for image_url in data.get("images", []):
        conn.execute(
            "INSERT INTO ItemImage (item_id, url) VALUES (?, ?)",
            (item_id, image_url),
        )
    conn.commit()
    item = conn.execute(
        "SELECT * FROM Item WHERE id = ?", (item_id,)
    ).fetchone()
    return item


@item_bp.route("", methods=["POST"])
@token_required
def create_item():
    data = json_body()
    require_str(data, "name")
    require_str(data, "category")
    trade_method = require_str(data, "trade_method")
    if trade_method not in TRADE_METHODS:
        raise APIError(400, "Invalid trade_method")
    description = data.get("description")
    if description is not None and not isinstance(description, str):
        raise APIError(400, "description must be a string")
    images = data.get("images", [])
    if not isinstance(images, list):
        raise APIError(400, "images must be a list")
    for image in images:
        if not isinstance(image, dict):
            raise APIError(422, "Each image must be an object with a url")
        if not valid_image_url(image.get("url")):
            raise APIError(
                422, "Invalid image url; only jpg or png is supported"
            )
    if images and isinstance(images[0], dict):
        data["images"] = [img["url"] for img in images]
    seller_id = g.current_user["id"]
    item = insert_new_item(data, seller_id)
    conn = get_db()
    return jsonify(serialize_item(conn, item)), 201


def query_items(conn, category=None, keyword=None,
                page=1, per_page=20):
    clauses = ["status = '正常'"]
    params = []
    if category is not None:
        clauses.append(
            "category_id = (SELECT id FROM Category WHERE name = ?)"
        )
        params.append(category)
    if keyword is not None:
        pattern = "%%%s%%" % keyword
        clauses.append("(name LIKE ? OR description LIKE ?)")
        params.extend([pattern, pattern])
    where = " AND ".join(clauses)
    total = conn.execute(
        "SELECT COUNT(*) FROM Item WHERE " + where, params
    ).fetchone()[0]
    if per_page is None:
        rows = conn.execute(
            "SELECT * FROM Item WHERE " + where
            + " ORDER BY created_at DESC, id DESC",
            params,
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM Item WHERE " + where
            + " ORDER BY created_at DESC, id DESC"
            + " LIMIT ? OFFSET ?",
            params + [per_page, (page - 1) * per_page],
        ).fetchall()
    data = [serialize_item(conn, row) for row in rows]
    return data, total


@item_bp.route("", methods=["GET"])
@token_required
def list_items():
    args = request.args
    page = parse_int_arg(args, "page", 1, minimum=1)
    per_page = parse_int_arg(args, "per_page", 20, maximum=100)
    category = args.get("category")
    keyword = args.get("q")
    conn = get_db()
    data, total = query_items(
        conn, category=category, keyword=keyword,
        page=page, per_page=per_page,
    )
    return jsonify({
        "data": data,
        "page": page,
        "per_page": per_page,
        "total": total,
    })


@item_bp.route("/<int:item_id>", methods=["GET"])
@token_required
def get_item(item_id):
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM Item WHERE id = ? AND status = '正常'", (item_id,)
    ).fetchone()
    if row is None:
        raise APIError(404, "Item not found")
    return jsonify(serialize_item(conn, row))


@item_bp.route("/<int:item_id>", methods=["PATCH"])
@token_required
def update_item(item_id):
    data = json_body()
    allowed = ("name", "category", "description", "trade_method")
    if not any(field in data for field in allowed):
        raise APIError(400, "No updatable fields provided")
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM Item WHERE id = ? AND status = '正常'", (item_id,)
    ).fetchone()
    if row is None:
        raise APIError(404, "Item not found")
    updates = {}
    if "name" in data:
        updates["name"] = require_str(data, "name")
    if "category" in data:
        category = require_str(data, "category")
        category_row = conn.execute(
            "SELECT id FROM Category WHERE name = ?", (category,)
        ).fetchone()
        if category_row is None:
            raise APIError(400, "Category not found")
        updates["category_id"] = category_row["id"]
    if "description" in data:
        description = data["description"]
        if description is not None and not isinstance(description, str):
            raise APIError(400, "description must be a string or null")
        updates["description"] = description
    if "trade_method" in data:
        trade_method = require_str(data, "trade_method")
        if trade_method not in TRADE_METHODS:
            raise APIError(400, "Invalid trade_method")
        updates["trade_method"] = trade_method
    assignments = ", ".join(
        "%s = ?" % field for field in updates
    )
    values = list(updates.values()) + [item_id]
    conn.execute(
        "UPDATE Item SET " + assignments + " WHERE id = ?", values
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM Item WHERE id = ?", (item_id,)
    ).fetchone()
    return jsonify(serialize_item(conn, row))


@item_bp.route("/<int:item_id>/archive", methods=["POST"])
@token_required
def archive_item(item_id):
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM Item WHERE id = ?", (item_id,)
    ).fetchone()
    if row is None:
        raise APIError(404, "Item not found")
    if row["status"] != "正常":
        raise APIError(409, "Only active items can be archived")
    conn.execute(
        "UPDATE Item SET status = '已下架' WHERE id = ?", (item_id,)
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM Item WHERE id = ?", (item_id,)
    ).fetchone()
    return jsonify(serialize_item(conn, row))


@item_bp.route("/<int:item_id>", methods=["DELETE"])
@token_required
def delete_item(item_id):
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM Item WHERE id = ?", (item_id,)
    ).fetchone()
    if row is None:
        raise APIError(404, "Item not found")
    conn.execute(
        "DELETE FROM ItemImage WHERE item_id = ?", (item_id,)
    )
    conn.execute("DELETE FROM Item WHERE id = ?", (item_id,))
    conn.commit()
    return jsonify({"deleted": True})
