import os
import uuid

from flask import Blueprint, current_app, g, jsonify, request

from .auth import token_required
from .db import get_db, insert_returning_id
from .errors import APIError
from .utils import json_body, parse_int_arg, require_str, row_to_dict

item_bp = Blueprint("items", __name__, url_prefix="/api/items")

TRADE_METHODS = ("自提", "邮寄", "线下交换")
MAX_IMAGE_SIZE = 5 * 1024 * 1024
# 文件头签名：上传文件的扩展名必须与内容一致
IMAGE_SIGNATURES = {
    "jpg": b"\xff\xd8\xff",
    "png": b"\x89PNG\r\n\x1a\n",
}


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
    # Include admin division fields (may be null for legacy items)
    for field in ("province", "city", "district", "street", "region"):
        data[field] = item[field]
    return data


def valid_image_url(url):
    if not isinstance(url, str):
        return False
    lowered = url.lower()
    return lowered.endswith(".jpg") or lowered.endswith(".png")


def image_extension(filename):
    """Return 'jpg' or 'png' for a supported file name, else None."""
    lowered = (filename or "").lower()
    for ext in IMAGE_SIGNATURES:
        if lowered.endswith("." + ext):
            return ext
    return None


def upload_item_image_file(conn, item_id, file, user_id):
    """Upload an image for an item owned by the given user.

    Shared by the API route and the page route. Validates ownership,
    file type/size/signature, stores the file and inserts an ItemImage row.
    Returns the serialized item.
    """
    row = owned_item_row(conn, item_id, user_id)
    if row["status"] != "正常":
        raise APIError(404, "Item not found")
    if file is None or file.filename == "":
        raise APIError(400, "No file part")
    ext = image_extension(os.path.basename(file.filename or ""))
    if ext is None:
        raise APIError(
            422, "Invalid image file; only jpg or png is supported"
        )
    # 只多读 1 字节即可判断超限，避免把超大文件整体读入内存
    data = file.read(MAX_IMAGE_SIZE + 1)
    if len(data) > MAX_IMAGE_SIZE:
        raise APIError(422, "Image exceeds 5MB limit")
    if not data.startswith(IMAGE_SIGNATURES[ext]):
        raise APIError(
            422, "File content is not a valid %s image" % ext
        )
    stored_name = "%s.%s" % (uuid.uuid4().hex, ext)
    upload_folder = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_folder, exist_ok=True)
    with open(os.path.join(upload_folder, stored_name), "wb") as f:
        f.write(data)
    conn.execute(
        "INSERT INTO ItemImage (item_id, url) VALUES (?, ?)",
        (item_id, "/uploads/" + stored_name),
    )
    conn.commit()
    return serialize_item(conn, row)


def owned_item_row(conn, item_id, user_id):
    """Return the item when the given user published it.

    Raises 404 when the item does not exist and 403 for any other
    user, so API and page handlers share one ownership check.
    """
    row = conn.execute(
        "SELECT * FROM Item WHERE id = ?", (item_id,)
    ).fetchone()
    if row is None:
        raise APIError(404, "Item not found")
    if row["seller_id"] != user_id:
        raise APIError(403, "Not the item owner")
    return row


def insert_new_item(data, seller_id):
    conn = get_db()
    category_row = conn.execute(
        "SELECT id FROM Category WHERE name = ?", (data["category"],)
    ).fetchone()
    if category_row is None:
        raise APIError(400, "Category not found")
    item_id = insert_returning_id(
        conn,
        "INSERT INTO Item (seller_id, category_id, name, description,"
        " trade_method, region, province, city, district, street, status)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '正常')",
        (seller_id, category_row["id"], data["name"],
         data.get("description"), data["trade_method"],
         data.get("region"),
         data.get("province"),
         data.get("city"),
         data.get("district"),
         data.get("street")),
    )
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
    # Admin division fields (province/city/district required, street optional)
    for field in ("province", "city", "district"):
        val = require_str(data, field)
        if not val.strip():
            raise APIError(400, f"{field} is required")
        data[field] = val.strip()
    street = data.get("street")
    if street is not None:
        if not isinstance(street, str):
            raise APIError(400, "street must be a string")
        data["street"] = street.strip() or None
    description = data.get("description")
    if description is not None and not isinstance(description, str):
        raise APIError(400, "description must be a string")
    region = data.get("region")
    if region is not None:
        if not isinstance(region, str):
            raise APIError(400, "region must be a string")
        region = region.strip() or None
        data["region"] = region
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


def serialize_items(conn, rows):
    """Serialize many item rows in bulk (no per-row queries)."""
    if not rows:
        return []
    cat_names = {
        row["id"]: row["name"]
        for row in conn.execute("SELECT id, name FROM Category")
    }
    images_by_item = {}
    ids = [row["id"] for row in rows]
    placeholders = ",".join("?" for _ in ids)
    query = (
        "SELECT item_id, url FROM ItemImage"
        " WHERE item_id IN (%s) ORDER BY item_id, id" % placeholders
    )
    for row in conn.execute(query, ids):
        images_by_item.setdefault(row["item_id"], []).append(row["url"])
    result = []
    for row in rows:
        entry = row_to_dict(row)
        if row["category_id"] in cat_names:
            entry["category"] = cat_names[row["category_id"]]
        entry["images"] = images_by_item.get(row["id"], [])
        # Include admin division fields (may be null for legacy items)
        for field in ("province", "city", "district", "street", "region"):
            entry[field] = row[field]
        result.append(entry)
    return result


def query_items(conn, category=None, keyword=None,
                region=None, province=None, city=None,
                district=None, street=None,
                page=1, per_page=20):
    clauses = ["status = '正常'"]
    params = []
    if category is not None:
        clauses.append(
            "category_id = (SELECT id FROM Category WHERE name = ?)"
        )
        params.append(category)
    if region is not None:
        clauses.append("region = ?")
        params.append(region)
    if province is not None:
        clauses.append("province = ?")
        params.append(province)
    if city is not None:
        clauses.append("city = ?")
        params.append(city)
    if district is not None:
        clauses.append("district = ?")
        params.append(district)
    if street is not None:
        clauses.append("street = ?")
        params.append(street)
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
    data = serialize_items(conn, rows)
    return data, total


@item_bp.route("/<int:item_id>/images", methods=["POST"])
@token_required
def upload_item_image(item_id):
    file = request.files.get("image")
    item = upload_item_image_file(
        get_db(), item_id, file, g.current_user["id"]
    )
    return jsonify(item), 201


@item_bp.route("", methods=["GET"])
@token_required
def list_items():
    args = request.args
    page = parse_int_arg(args, "page", 1, minimum=1)
    per_page = parse_int_arg(args, "per_page", 20, maximum=100)
    category = args.get("category")
    keyword = args.get("q")
    region = args.get("region")
    if region is not None:
        region = region.strip() or None
    province = args.get("province")
    if province is not None:
        province = province.strip() or None
    city = args.get("city")
    if city is not None:
        city = city.strip() or None
    district = args.get("district")
    if district is not None:
        district = district.strip() or None
    street = args.get("street")
    if street is not None:
        street = street.strip() or None
    conn = get_db()
    data, total = query_items(
        conn, category=category, keyword=keyword, region=region,
        province=province, city=city, district=district, street=street,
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


def update_item_fields(conn, item_id, data, user_id):
    allowed = ("name", "category", "description", "trade_method",
               "region", "province", "city", "district", "street")
    if not any(field in data for field in allowed):
        raise APIError(400, "No updatable fields provided")
    row = conn.execute(
        "SELECT * FROM Item WHERE id = ? AND status = '正常'", (item_id,)
    ).fetchone()
    if row is None:
        raise APIError(404, "Item not found")
    if row["seller_id"] != user_id:
        raise APIError(403, "Not the item owner")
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
    if "region" in data:
        region = data["region"]
        if region is not None and not isinstance(region, str):
            raise APIError(400, "region must be a string or null")
        updates["region"] = (region.strip() or None) if region else None
    for field in ("province", "city", "district", "street"):
        if field in data:
            val = data[field]
            if val is not None and not isinstance(val, str):
                raise APIError(400, f"{field} must be a string or null")
            updates[field] = (val.strip() or None) if val else None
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
    return row


def archive_item_by_id(conn, item_id, user_id):
    row = owned_item_row(conn, item_id, user_id)
    if row["status"] != "正常":
        raise APIError(409, "Only active items can be archived")
    conn.execute(
        "UPDATE Item SET status = '已下架' WHERE id = ?", (item_id,)
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM Item WHERE id = ?", (item_id,)
    ).fetchone()
    return row


def delete_item_by_id(conn, item_id, user_id):
    row = owned_item_row(conn, item_id, user_id)
    conn.execute(
        "DELETE FROM ItemImage WHERE item_id = ?", (item_id,)
    )
    conn.execute("DELETE FROM Item WHERE id = ?", (item_id,))
    conn.commit()
    return row


@item_bp.route("/<int:item_id>", methods=["PATCH"])
@token_required
def update_item(item_id):
    data = json_body()
    conn = get_db()
    row = update_item_fields(
        conn, item_id, data, g.current_user["id"]
    )
    return jsonify(serialize_item(conn, row))


@item_bp.route("/<int:item_id>/archive", methods=["POST"])
@token_required
def archive_item(item_id):
    conn = get_db()
    row = archive_item_by_id(conn, item_id, g.current_user["id"])
    return jsonify(serialize_item(conn, row))


@item_bp.route("/<int:item_id>", methods=["DELETE"])
@token_required
def delete_item(item_id):
    conn = get_db()
    delete_item_by_id(conn, item_id, g.current_user["id"])
    return jsonify({"deleted": True})
