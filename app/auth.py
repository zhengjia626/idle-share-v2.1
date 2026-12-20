import hashlib
import secrets
from functools import wraps

from flask import Blueprint, g, jsonify, request

from .db import get_db
from .errors import APIError
from .utils import json_body, require_str, row_to_dict

_tokens = {}


def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000
    )
    return "pbkdf2$sha256$%s$%s" % (salt, digest.hex())


def verify_password(password, stored):
    parts = stored.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2" or parts[1] != "sha256":
        return False
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), parts[2].encode("utf-8"), 100000
    )
    return digest.hex() == parts[3]


def issue_token(user_id):
    token = secrets.token_hex(32)
    _tokens[token] = user_id
    return token


def get_current_user():
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise APIError(401, "Missing or invalid Authorization header")
    token = auth_header.split(" ", 1)[1].strip()
    user_id = _tokens.get(token)
    if user_id is None:
        raise APIError(401, "Invalid token")
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM User WHERE id = ?", (user_id,)
    ).fetchone()
    if row is None:
        raise APIError(401, "Invalid token")
    return row_to_dict(row)


def token_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        g.current_user = get_current_user()
        return view(*args, **kwargs)
    return wrapped


def register_user(username, email, password):
    conn = get_db()
    if conn.execute(
        "SELECT 1 FROM User WHERE username = ?", (username,)
    ).fetchone():
        raise APIError(409, "Username already exists")
    if conn.execute(
        "SELECT 1 FROM User WHERE email = ?", (email,)
    ).fetchone():
        raise APIError(409, "Email already exists")
    conn.execute(
        "INSERT INTO User (username, email, password) VALUES (?, ?, ?)",
        (username, email, hash_password(password)),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM User WHERE username = ?", (username,)
    ).fetchone()
    return row_to_dict(row)


def login_user(username, password):
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM User WHERE username = ?", (username,)
    ).fetchone()
    if row is None or not verify_password(password, row["password"]):
        raise APIError(401, "Invalid username or password")
    token = issue_token(row["id"])
    return token, row_to_dict(row)


auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.route("/register", methods=["POST"])
def register():
    data = json_body()
    username = require_str(data, "username")
    email = require_str(data, "email")
    password = require_str(data, "password")
    user = register_user(username, email, password)
    token = issue_token(user["id"])
    user.pop("password", None)
    return jsonify({"token": token, "user": user}), 201


@auth_bp.route("/login", methods=["POST"])
def login():
    data = json_body()
    username = require_str(data, "username")
    password = require_str(data, "password")
    token, user = login_user(username, password)
    user.pop("password", None)
    return jsonify({"token": token, "user": user})
