from flask import (
    Blueprint,
    abort,
    current_app,
    g,
    redirect,
    render_template,
    request,
    send_from_directory,
)
from urllib.parse import urlencode

from .utils import parse_int_arg

from .auth import (
    COOKIE_NAME,
    clear_session_cookie,
    issue_token,
    login_user,
    register_user,
    resolve_token,
    revoke_token,
    set_session_cookie,
    user_for_token,
)
from .db import get_db
from .errors import APIError
from .items import (
    TRADE_METHODS,
    archive_item_by_id,
    delete_item_by_id,
    insert_new_item,
    owned_item_row,
    query_items,
    serialize_item,
    serialize_items,
    upload_item_image_file,
    update_item_fields,
)
from .requests import (
    serialize_request,
    create_request_for_user,
    set_request_status,
    REQUEST_TYPES,
    REQUEST_STATUSES,
)
from .notifications import (
    count_unread_for,
    fetch_notification,
    list_notifications_for,
    mark_notification_read,
    reply_to_notification,
)
from .me import (
    fetch_user,
    get_me_summary,
    serialize_user,
    update_profile,
)
from .messages import (
    display_names,
    list_messages,
    post_message,
    request_ids_for_notifications,
    thread_participants,
)
from .trade import (
    serialize_trade,
    complete_trade_for_user,
    cancel_trade_for_user,
    fetch_trade,
    STATUS_ACTIONS,
    TRADE_STATUSES,
)
from .reviews import (
    get_trade_participants,
    list_review_summary,
    user_display_name,
)

web_bp = Blueprint("web", __name__)

# 上传文件名是随机 UUID，内容不再变化，可长期缓存
UPLOAD_CACHE_SECONDS = 30 * 24 * 60 * 60

# 公开路由白名单：其余页面（全部写操作与个人页面）都要求登录
PUBLIC_WEB_ENDPOINTS = frozenset([
    "web.index",
    "web.item_detail",
    "web.uploaded_file",
    "web.login_page",
    "web.login_submit",
    "web.register_page",
    "web.register_submit",
])


def current_user():
    """Return the logged-in user of the session cookie, or None.

    Pages identify the user by the Cookie only; the API uses the
    Authorization header (see app.auth.get_current_user).
    """
    if "current_user" not in g:
        g.current_user = user_for_token(
            request.cookies.get(COOKIE_NAME)
        )
    return g.current_user


def current_user_id():
    user = current_user()
    if user is None:
        raise APIError(401, "Login required")
    return user["id"]


@web_bp.before_request
def require_login_for_pages():
    """Send anonymous visitors to the login page.

    Public pages are listed in PUBLIC_WEB_ENDPOINTS; every other
    route (all writes and all personal pages) needs a session, so
    the service layer never has to answer an anonymous page
    request with a JSON 401.
    """
    if request.endpoint in PUBLIC_WEB_ENDPOINTS:
        return None
    if current_user() is None:
        return redirect("/login")
    return None


@web_bp.errorhandler(APIError)
def render_page_error(error):
    """Render business errors on page routes as HTML, not JSON."""
    if request.endpoint == "web.login_submit":
        template = "login.html"
    elif request.endpoint == "web.register_submit":
        template = "register.html"
    else:
        template = "error.html"
    return render_template(
        template, error=error.message
    ), error.status_code


@web_bp.app_context_processor
def inject_nav_user():
    """Expose the logged-in user and unread notification count to templates."""
    user = current_user()
    nav_unread = 0
    if user is not None:
        nav_unread = count_unread_for(user["id"])
    return {"nav_user": user, "nav_unread": nav_unread}


def trade_participants(trade_id):
    conn = get_db()
    row = fetch_trade(conn, trade_id)
    if row is None:
        raise APIError(404, "Trade not found")
    req = conn.execute(
        "SELECT from_user_id FROM ExchangeRequest WHERE id = ?",
        (row["request_id"],),
    ).fetchone()
    if req is None:
        raise APIError(404, "Trade not found")
    item = conn.execute(
        "SELECT seller_id FROM Item WHERE id = ("
        " SELECT target_item_id FROM ExchangeRequest"
        " WHERE id = ?)", (row["request_id"],),
    ).fetchone()
    seller_id = item["seller_id"] if item is not None else None
    return (req["from_user_id"], seller_id)


def check_trade_access(trade_id):
    uid = current_user_id()
    participants = trade_participants(trade_id)
    if uid not in participants:
        raise APIError(403, "Not a participant of this trade")


def _request_entries(user_id, status=None):
    conn = get_db()
    clauses = [
        "(from_user_id = ?"
        " OR target_item_id IN (SELECT id FROM Item"
        " WHERE seller_id = ?))"
    ]
    params = [user_id, user_id]
    if status is not None:
        clauses.append("status = ?")
        params.append(status)
    where = " WHERE " + " AND ".join(clauses)
    rows = conn.execute(
        "SELECT * FROM ExchangeRequest" + where +
        " ORDER BY created_at DESC, id DESC",
        params,
    ).fetchall()
    data = []
    item_ids = sorted({
        row["target_item_id"] for row in rows
    } | {
        row["offered_item_id"] for row in rows
        if row["offered_item_id"] is not None
    })
    item_info = {}
    if item_ids:
        placeholders = ",".join("?" for _ in item_ids)
        query = (
            "SELECT id, name, seller_id FROM Item"
            " WHERE id IN (%s)" % placeholders
        )
        for row in conn.execute(query, item_ids):
            item_info[row["id"]] = (row["name"], row["seller_id"])
    for row in rows:
        entry = serialize_request(row)
        name, seller_id = item_info.get(
            row["target_item_id"], ("", None)
        )
        entry["target_item_name"] = name
        offered = item_info.get(row["offered_item_id"])
        entry["offered_item_name"] = offered[0] if offered else ""
        entry["can_respond"] = seller_id == user_id
        entry["can_cancel"] = row["from_user_id"] == user_id
        data.append(entry)
    return data


def _render_requests_error(user_id, message):
    return render_template(
        "requests.html",
        requests=_request_entries(user_id),
        status="",
        statuses=REQUEST_STATUSES,
        error=message,
    )


def _trade_entries(user_id, status=None):
    conn = get_db()
    sql = (
        "SELECT t.* FROM Trade t"
        " JOIN ExchangeRequest r ON r.id = t.request_id"
        " JOIN Item i ON i.id = r.target_item_id"
    )
    where_parts = ["(r.from_user_id = ? OR i.seller_id = ?)"]
    params = [user_id, user_id]
    if status is not None:
        where_parts.append("t.status = ?")
        params.append(status)
    where = " WHERE " + " AND ".join(where_parts)
    rows = conn.execute(
        sql + where + " ORDER BY t.created_at DESC, t.id DESC",
        params,
    ).fetchall()
    data = []
    for row in rows:
        entry = serialize_trade(row)
        entry["transitions"] = list(STATUS_ACTIONS.get(row["status"], ()))
        data.append(entry)
    return data


def build_pagination(args, total, per_page, page):
    """Build page links for the home list, preserving filter query args."""
    if total > 0:
        total_pages = max(1, (total + per_page - 1) // per_page)
    else:
        total_pages = 1
    pages = []
    for p in range(1, total_pages + 1):
        params = [
            (k, v) for k, v in args.items()
            if k not in ("page", "per_page")
        ]
        params.append(("page", str(p)))
        query = urlencode(params)
        url = "/" + ("?" + query if query else "")
        pages.append({"url": url, "page": p, "current": p == page})
    return {
        "pages": pages,
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
    }


@web_bp.route("/", methods=["GET"])
def index():
    conn = get_db()
    q = request.args.get("q")
    if q is not None:
        q = q.strip()
        if q == "":
            q = None
    category = request.args.get("category")
    if category is not None:
        category = category.strip()
        if category == "":
            category = None
    region = request.args.get("region")
    if region is not None:
        region = region.strip()
        if region == "":
            region = None
    province = request.args.get("province")
    if province is not None:
        province = province.strip()
        if province == "":
            province = None
    city = request.args.get("city")
    if city is not None:
        city = city.strip()
        if city == "":
            city = None
    district = request.args.get("district")
    if district is not None:
        district = district.strip()
        if district == "":
            district = None
    street = request.args.get("street")
    if street is not None:
        street = street.strip()
        if street == "":
            street = None
    try:
        page = parse_int_arg(request.args, "page", 1, minimum=1)
        per_page = parse_int_arg(request.args, "per_page", 20, maximum=100)
    except APIError:
        abort(400)
    data, total = query_items(
        conn, category=category, keyword=q, region=region,
        province=province, city=city, district=district, street=street,
        page=page, per_page=per_page
    )
    items = []
    for item in data:
        item["category_name"] = item.get("category", "")
        items.append(item)
    cat_rows = conn.execute(
        "SELECT name FROM Category ORDER BY name"
    ).fetchall()
    categories = [row["name"] for row in cat_rows]
    # Admin division dropdowns: distinct values for each level
    province_rows = conn.execute(
        "SELECT DISTINCT province FROM Item"
        " WHERE status = '正常' AND province IS NOT NULL AND province != ''"
        " ORDER BY province"
    ).fetchall()
    provinces = [row["province"] for row in province_rows]
    city_rows = conn.execute(
        "SELECT DISTINCT city FROM Item"
        " WHERE status = '正常' AND city IS NOT NULL AND city != ''"
        " ORDER BY city"
    ).fetchall()
    cities = [row["city"] for row in city_rows]
    district_rows = conn.execute(
        "SELECT DISTINCT district FROM Item"
        " WHERE status = '正常' AND district IS NOT NULL AND district != ''"
        " ORDER BY district"
    ).fetchall()
    districts = [row["district"] for row in district_rows]
    street_rows = conn.execute(
        "SELECT DISTINCT street FROM Item"
        " WHERE status = '正常' AND street IS NOT NULL AND street != ''"
        " ORDER BY street"
    ).fetchall()
    streets = [row["street"] for row in street_rows]
    # Legacy region for backward compat
    region_rows = conn.execute(
        "SELECT DISTINCT region FROM Item"
        " WHERE status = '正常' AND region IS NOT NULL AND region != ''"
        " ORDER BY region"
    ).fetchall()
    regions = [row["region"] for row in region_rows]
    pagination = build_pagination(request.args, total, per_page, page)
    # Load admin divisions JSON for cascading dropdowns
    import json
    from pathlib import Path
    admin_div_path = Path(current_app.static_folder) / "admin-divisions.json"
    admin_divisions = {}
    if admin_div_path.exists():
        with admin_div_path.open(encoding="utf-8") as f:
            admin_divisions = json.load(f)
    return render_template(
        "index.html",
        items=items,
        categories=categories,
        regions=regions,
        region=region or "",
        provinces=provinces,
        province=province or "",
        cities=cities,
        city=city or "",
        districts=districts,
        district=district or "",
        streets=streets,
        street=street or "",
        q=q or "",
        category=category or "",
        page=page,
        per_page=per_page,
        total=total,
        pagination=pagination,
        admin_divisions=admin_divisions,
    )


def _offerable_items(conn, item_id):
    """The logged-in user's active items, for the swap select."""
    user = current_user()
    if user is None:
        return []
    rows = conn.execute(
        "SELECT id, name FROM Item"
        " WHERE seller_id = ? AND status = '正常' AND id != ?"
        " ORDER BY id",
        (user["id"], item_id),
    ).fetchall()
    return [{"id": row["id"], "name": row["name"]} for row in rows]


def _render_item_detail(conn, item_id, error=None):
    row = conn.execute(
        "SELECT * FROM Item WHERE id = ? AND status = '正常'",
        (item_id,),
    ).fetchone()
    if row is None:
        abort(404)
    data = serialize_item(conn, row)
    data["category_name"] = data.get("category", "")
    user = current_user()
    can_upload = user is not None and data.get("seller_id") == user["id"]
    status = error.status_code if hasattr(error, "status_code") else 200
    return render_template(
        "item_detail.html",
        item=data,
        my_items=_offerable_items(conn, item_id),
        can_upload=can_upload,
        error=error,
    ), status


@web_bp.route("/items/<int:item_id>", methods=["GET"])
def item_detail(item_id):
    return _render_item_detail(get_db(), item_id)


@web_bp.route("/uploads/<path:filename>", methods=["GET"])
def uploaded_file(filename):
    """Serve an uploaded item image; traversal is rejected with 404."""
    response = send_from_directory(
        current_app.config["UPLOAD_FOLDER"], filename,
        max_age=UPLOAD_CACHE_SECONDS,
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@web_bp.route("/items/new", methods=["GET"])
def new_item_page():
    conn = get_db()
    rows = conn.execute(
        "SELECT name FROM Category ORDER BY id"
    ).fetchall()
    categories = [row["name"] for row in rows]
    # Load admin divisions JSON for cascading dropdowns
    import json
    from pathlib import Path
    admin_div_path = Path(current_app.static_folder) / "admin-divisions.json"
    admin_divisions = {}
    if admin_div_path.exists():
        with admin_div_path.open(encoding="utf-8") as f:
            admin_divisions = json.load(f)
    provinces = list(admin_divisions.keys())
    return render_template(
        "item_new.html",
        categories=categories,
        admin_divisions=admin_divisions,
        provinces=provinces,
    )


@web_bp.route("/items/new", methods=["POST"])
def create_item_page():
    data = {
        "name": request.form.get("name", ""),
        "category": request.form.get("category", ""),
        "trade_method": request.form.get("trade_method", ""),
        "region": request.form.get("region", "").strip() or None,
        "province": request.form.get("province", "").strip() or None,
        "city": request.form.get("city", "").strip() or None,
        "district": request.form.get("district", "").strip() or None,
        "street": request.form.get("street", "").strip() or None,
    }
    description = request.form.get("description")
    if description:
        data["description"] = description
    if not data["name"]:
        raise APIError(400, "Missing required field 'name'")
    if data["trade_method"] not in TRADE_METHODS:
        raise APIError(400, "Invalid trade_method")
    # Validate required admin division fields (province/city/district)
    for field in ("province", "city", "district"):
        if not data.get(field):
            raise APIError(400, f"Missing required field '{field}'")
    item = insert_new_item(data, current_user_id())
    return redirect("/items/%d" % item["id"])


def _my_items_for(user_id):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM Item WHERE seller_id = ?"
        " ORDER BY created_at DESC, id DESC",
        (user_id,),
    ).fetchall()
    return serialize_items(conn, rows)


def _render_my_items_error(user_id, message):
    return render_template(
        "my_items.html",
        items=_my_items_for(user_id),
        error=message,
    )


@web_bp.route("/items/mine", methods=["GET"])
def my_items_page():
    user_id = current_user_id()
    return render_template(
        "my_items.html", items=_my_items_for(user_id)
    )


@web_bp.route("/items/<int:item_id>/edit", methods=["GET"])
def edit_item_page(item_id):
    user_id = current_user_id()
    try:
        row = owned_item_row(get_db(), item_id, user_id)
        if row["status"] != "正常":
            raise APIError(409, "Only active items can be edited")
        data = serialize_item(get_db(), row)
    except APIError as e:
        return _render_my_items_error(user_id, e.message)
    categories = [
        r["name"]
        for r in get_db().execute(
            "SELECT name FROM Category ORDER BY id"
        ).fetchall()
    ]
    # Load admin divisions JSON for cascading dropdowns
    import json
    from pathlib import Path
    admin_div_path = Path(current_app.static_folder) / "admin-divisions.json"
    admin_divisions = {}
    if admin_div_path.exists():
        with admin_div_path.open(encoding="utf-8") as f:
            admin_divisions = json.load(f)
    provinces = list(admin_divisions.keys())
    return render_template(
        "item_edit.html",
        item=data,
        categories=categories,
        admin_divisions=admin_divisions,
        provinces=provinces,
    )


@web_bp.route("/items/<int:item_id>/edit", methods=["POST"])
def update_item_page(item_id):
    user_id = current_user_id()
    try:
        row = owned_item_row(get_db(), item_id, user_id)
        if row["status"] != "正常":
            raise APIError(409, "Only active items can be edited")
        data = {
            "name": request.form.get("name", ""),
            "category": request.form.get("category", ""),
            "trade_method": request.form.get("trade_method", ""),
            "region": request.form.get("region", "").strip() or None,
            "province": request.form.get("province", "").strip() or None,
            "city": request.form.get("city", "").strip() or None,
            "district": request.form.get("district", "").strip() or None,
            "street": (
                request.form.get("street", "").strip() or None
            ),
        }
        description = request.form.get("description")
        if description:
            data["description"] = description
        if not data["name"]:
            raise APIError(400, "Missing required field 'name'")
        if data["trade_method"] not in TRADE_METHODS:
            raise APIError(400, "Invalid trade_method")
        # Validate required admin division fields if provided
        # (province/city/district)
        for field in ("province", "city", "district"):
            if field in data and data[field] is not None and data[field] == "":
                raise APIError(400, f"Missing required field '{field}'")
        conn = get_db()
        update_item_fields(conn, item_id, data, user_id)
    except APIError as e:
        return _render_my_items_error(user_id, e.message)
    return redirect("/items/%d" % item_id)


@web_bp.route("/items/<int:item_id>/archive", methods=["POST"])
def archive_item_page(item_id):
    user_id = current_user_id()
    try:
        owned_item_row(get_db(), item_id, user_id)
        conn = get_db()
        archive_item_by_id(conn, item_id, user_id)
    except APIError as e:
        return _render_my_items_error(user_id, e.message)
    return redirect("/items/mine")


@web_bp.route("/items/<int:item_id>/images", methods=["POST"])
def upload_item_image_page(item_id):
    user_id = current_user_id()
    try:
        file = request.files.get("image")
        upload_item_image_file(get_db(), item_id, file, user_id)
    except APIError as e:
        return _render_item_detail(get_db(), item_id, error=e)
    return redirect("/items/%d" % item_id)


@web_bp.route("/items/<int:item_id>/delete", methods=["POST"])
def delete_item_page(item_id):
    user_id = current_user_id()
    try:
        owned_item_row(get_db(), item_id, user_id)
        conn = get_db()
        delete_item_by_id(conn, item_id, user_id)
    except APIError as e:
        return _render_my_items_error(user_id, e.message)
    return redirect("/items/mine")


@web_bp.route("/login", methods=["GET"])
def login_page():
    return render_template("login.html")


@web_bp.route("/login", methods=["POST"])
def login_submit():
    username = request.form.get("username")
    password = request.form.get("password")
    if not username or not password:
        raise APIError(400, "Missing username or password")
    token, user = login_user(username, password)
    response = redirect("/")
    set_session_cookie(response, token)
    return response


@web_bp.route("/register", methods=["GET"])
def register_page():
    return render_template("register.html")


@web_bp.route("/register", methods=["POST"])
def register_submit():
    username = request.form.get("username")
    email = request.form.get("email")
    password = request.form.get("password")
    if not username or not email or not password:
        raise APIError(400, "Missing required fields")
    user = register_user(username, email, password)
    response = redirect("/")
    set_session_cookie(response, issue_token(user["id"]))
    return response


@web_bp.route("/logout", methods=["POST"])
def logout_submit():
    token = request.cookies.get(COOKIE_NAME)
    if token and resolve_token(token) is not None:
        revoke_token(token)
    response = redirect("/")
    clear_session_cookie(response)
    return response


@web_bp.route("/requests", methods=["GET"])
def requests_page():
    user_id = current_user_id()
    status = request.args.get("status")
    if status is not None:
        status = status.strip()
        if status == "" or status not in REQUEST_STATUSES:
            status = None
    entries = _request_entries(user_id, status)
    return render_template(
        "requests.html",
        requests=entries,
        status=status or "",
        statuses=REQUEST_STATUSES,
    )


@web_bp.route("/trades", methods=["GET"])
def trades_page():
    user_id = current_user_id()
    status = request.args.get("status")
    if status is not None:
        status = status.strip()
        if status == "" or status not in TRADE_STATUSES:
            status = None
    entries = _trade_entries(user_id, status)
    return render_template(
        "trades.html",
        trades=entries,
        status=status or "",
        statuses=TRADE_STATUSES,
    )


def _render_notifications(user_id, error=None):
    """The inbox, each notification carrying its request context."""
    entries = list_notifications_for(user_id)
    request_ids = request_ids_for_notifications(get_db(), entries)
    for entry, request_id in zip(entries, request_ids):
        entry["request_id"] = request_id
    return render_template(
        "notifications.html", notifications=entries, error=error
    )


@web_bp.route("/notifications", methods=["GET"])
def notifications_page():
    return _render_notifications(current_user_id())


@web_bp.route("/notifications/<int:nid>/read", methods=["POST"])
def mark_notification_read_page(nid):
    user_id = current_user_id()
    try:
        row = fetch_notification(get_db(), nid)
        if row is None:
            raise APIError(404, "Notification not found")
        if row["recipient_id"] != user_id:
            raise APIError(
                403, "Not the recipient of this notification"
            )
        mark_notification_read(nid)
    except APIError as e:
        return _render_notifications(user_id, error=e.message)
    return redirect("/notifications")


@web_bp.route("/notifications/<int:nid>/reply", methods=["POST"])
def reply_notification_page(nid):
    user_id = current_user_id()
    try:
        message = reply_to_notification(
            nid, request.form.get("content", ""), user_id
        )
    except APIError as e:
        return _render_notifications(user_id, error=e.message)
    return redirect("/requests/%d/messages" % message["request_id"])


@web_bp.route("/me", methods=["GET"])
def me_page():
    user_id = current_user_id()
    conn = get_db()
    user = fetch_user(conn, user_id)
    profile = serialize_user(user)
    summary = get_me_summary(conn, user_id)
    return render_template("me.html", user=profile, summary=summary)


@web_bp.route("/me", methods=["POST"])
def update_me_page():
    user_id = current_user_id()
    data = {}
    if "display_name" in request.form:
        data["display_name"] = request.form.get("display_name") or None
    if "bio" in request.form:
        data["bio"] = request.form.get("bio") or None
    update_profile(user_id, data)
    return redirect("/me")


def _optional_form_int(raw, field):
    """An integer form field that may be left blank (None)."""
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        raise APIError(400, "Invalid %s" % field)


@web_bp.route("/items/<int:item_id>/request", methods=["POST"])
def create_request_page(item_id):
    request_type = request.form.get("request_type", "")
    trade_method = request.form.get("trade_method", "")
    if request_type not in REQUEST_TYPES:
        raise APIError(400, "Invalid request_type")
    if trade_method not in TRADE_METHODS:
        raise APIError(400, "Invalid trade_method")
    offered_item_id = _optional_form_int(
        request.form.get("offered_item_id", ""), "offered_item_id"
    )
    try:
        create_request_for_user(
            current_user_id(), item_id, request_type, trade_method,
            offered_item_id,
        )
    except APIError as e:
        return _render_item_detail(get_db(), item_id, error=e.message)
    return redirect("/requests")


@web_bp.route("/requests/<int:request_id>/respond", methods=["POST"])
def respond_request_page(request_id):
    user_id = current_user_id()
    respond = request.form.get("respond", "")
    if respond not in ("accept", "reject"):
        return _render_requests_error(
            user_id, "Invalid respond value"
        )
    try:
        set_request_status(
            request_id,
            "已接受" if respond == "accept" else "已拒绝",
            user_id,
        )
    except APIError as e:
        return _render_requests_error(user_id, e.message)
    return redirect("/requests")


@web_bp.route("/requests/<int:request_id>/cancel", methods=["POST"])
def cancel_request_page(request_id):
    user_id = current_user_id()
    try:
        set_request_status(request_id, "已取消", user_id)
    except APIError as e:
        return _render_requests_error(user_id, e.message)
    return redirect("/requests")


def _thread_context(conn, request_id, user_id):
    """Everything the negotiation page shows about a request."""
    row, participants = thread_participants(conn, request_id)
    if user_id not in participants:
        raise APIError(403, "Not a participant of this request")
    item = conn.execute(
        "SELECT * FROM Item WHERE id = ?", (row["target_item_id"],)
    ).fetchone()
    offered_item = None
    if row["offered_item_id"] is not None:
        offered_item = conn.execute(
            "SELECT * FROM Item WHERE id = ?",
            (row["offered_item_id"],),
        ).fetchone()
    trade = conn.execute(
        "SELECT * FROM Trade WHERE request_id = ?", (request_id,)
    ).fetchone()
    other_ids = [
        p for p in participants if p is not None and p != user_id
    ]
    names = display_names(conn, other_ids)
    return {
        "req": row,
        "item": item,
        "offered_item": offered_item,
        "trade": trade,
        "other_name": names.get(other_ids[0]) if other_ids else None,
        "messages": list_messages(request_id, user_id),
    }


def _render_thread(request_id, user_id, error=None):
    context = _thread_context(get_db(), request_id, user_id)
    context["error"] = error
    return render_template("request_messages.html", **context)


@web_bp.route("/requests/<int:request_id>/messages", methods=["GET"])
def request_messages_page(request_id):
    return _render_thread(request_id, current_user_id())


@web_bp.route("/requests/<int:request_id>/messages", methods=["POST"])
def post_message_page(request_id):
    user_id = current_user_id()
    try:
        post_message(request_id, user_id, request.form.get("content", ""))
    except APIError as e:
        return _render_thread(request_id, user_id, error=e.message)
    return redirect("/requests/%d/messages" % request_id)


@web_bp.route("/trades/<int:trade_id>/complete", methods=["POST"])
def complete_trade_page(trade_id):
    try:
        check_trade_access(trade_id)
        complete_trade_for_user(trade_id)
    except APIError as e:
        return render_template(
            "trades.html", trades=_trade_entries(current_user_id()),
            error=e.message,
        )
    return redirect("/trades")


@web_bp.route("/trades/<int:trade_id>/cancel", methods=["POST"])
def cancel_trade_page(trade_id):
    try:
        check_trade_access(trade_id)
        cancel_trade_for_user(trade_id)
    except APIError as e:
        return render_template(
            "trades.html", trades=_trade_entries(current_user_id()),
            error=e.message,
        )
    return redirect("/trades")


def _user_row(conn, user_id):
    return conn.execute(
        "SELECT * FROM \"User\" WHERE id = ?", (user_id,)
    ).fetchone()


def _trade_detail_data(conn, trade_id):
    trade = fetch_trade(conn, trade_id)
    if trade is None:
        abort(404)
    participants = get_trade_participants(conn, trade_id)
    req = conn.execute(
        "SELECT * FROM ExchangeRequest WHERE id = ?",
        (trade["request_id"],),
    ).fetchone()
    if req is None:
        abort(404)
    item = conn.execute(
        "SELECT * FROM Item WHERE id = ?", (req["target_item_id"],)
    ).fetchone()
    if item is None:
        abort(404)
    offered_item = None
    if req["offered_item_id"] is not None:
        offered_item = conn.execute(
            "SELECT * FROM Item WHERE id = ?",
            (req["offered_item_id"],),
        ).fetchone()
    from_user = _user_row(conn, req["from_user_id"])
    seller_user = _user_row(conn, item["seller_id"])
    from_reviews = conn.execute(
        "SELECT * FROM Review WHERE reviewee_id = ?",
        (from_user["id"],),
    ).fetchall()
    seller_reviews = conn.execute(
        "SELECT * FROM Review WHERE reviewee_id = ?",
        (seller_user["id"],),
    ).fetchall()
    return {
        "trade": trade,
        "req": req,
        "item": item,
        "offered_item": offered_item,
        "from_user": from_user,
        "seller_user": seller_user,
        "participants": participants,
        "from_reviews": from_reviews,
        "seller_reviews": seller_reviews,
    }


def _trust_of(rows):
    count = len(rows)
    if count == 0:
        avg = None
    else:
        avg = round(sum(r["rating"] for r in rows) / count, 1)
    return avg, count


def _render_trade_detail(conn, trade_id, error=None):
    data = _trade_detail_data(conn, trade_id)
    from_avg, from_count = _trust_of(data["from_reviews"])
    seller_avg, seller_count = _trust_of(data["seller_reviews"])
    from_entries = [
        list_review_summary(
            row,
            user_display_name(conn, row["reviewer_id"]),
        )
        for row in data["from_reviews"]
    ]
    seller_entries = [
        list_review_summary(
            row,
            user_display_name(conn, row["reviewer_id"]),
        )
        for row in data["seller_reviews"]
    ]
    uid = current_user_id()
    is_participant = uid in data["participants"]
    trade_completed = data["trade"]["status"] == "已完成"
    already_reviewed = any(
        r["reviewer_id"] == uid
        for r in data["from_reviews"] + data["seller_reviews"]
    )
    show_form = is_participant and trade_completed and not already_reviewed
    return render_template(
        "trade_detail.html",
        trade=data["trade"],
        req=data["req"],
        item=data["item"],
        offered_item=data["offered_item"],
        from_user=data["from_user"],
        seller_user=data["seller_user"],
        from_trust_avg=from_avg,
        from_trust_count=from_count,
        seller_trust_avg=seller_avg,
        seller_trust_count=seller_count,
        from_reviews=from_entries,
        seller_reviews=seller_entries,
        show_form=show_form,
        error=error,
    )


@web_bp.route("/trades/<int:trade_id>", methods=["GET"])
def trade_detail_page(trade_id):
    conn = get_db()
    if current_user_id() not in trade_participants(trade_id):
        raise APIError(403, "Not a participant of this trade")
    return _render_trade_detail(conn, trade_id)


@web_bp.route("/trades/<int:trade_id>/review", methods=["POST"])
def submit_trade_review(trade_id):
    conn = get_db()
    data = _trade_detail_data(conn, trade_id)
    uid = current_user_id()
    if uid not in data["participants"]:
        raise APIError(403, "Only trade participants can review")
    if data["trade"]["status"] != "已完成":
        return _render_trade_detail(
            conn, trade_id,
            error="Trade must be completed before review",
        )
    if any(
        r["reviewer_id"] == uid
        for r in data["from_reviews"] + data["seller_reviews"]
    ):
        return _render_trade_detail(
            conn, trade_id, error="Already reviewed this trade"
        )
    rating = request.form.get("rating", "")
    if rating not in ("1", "2", "3", "4", "5"):
        return _render_trade_detail(
            conn, trade_id, error="Invalid rating"
        )
    comment = request.form.get("comment", "")
    if uid == data["participants"][0]:
        reviewee_id = data["participants"][1]
    else:
        reviewee_id = data["participants"][0]
    conn.execute(
        "INSERT INTO Review (trade_id, reviewer_id, reviewee_id,"
        " rating, comment) VALUES (?, ?, ?, ?, ?)",
        (trade_id, uid, reviewee_id, int(rating), comment or None),
    )
    conn.commit()
    return redirect("/trades/%d" % trade_id)
