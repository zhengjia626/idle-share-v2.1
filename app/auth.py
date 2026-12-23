import hashlib
import os
import secrets
import time
from functools import wraps

from flask import Blueprint, g, jsonify, request

from .db import get_db
from .errors import APIError
from .utils import json_body, require_str, row_to_dict

TOKEN_TTL_SECONDS = 7 * 24 * 60 * 60
COOKIE_NAME = "idle_share_token"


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


def hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_token(user_id):
    """Issue a new token and persist only its SHA-256 digest.

    Expired rows are purged first so the table does not grow forever.
    """
    token = secrets.token_hex(32)
    conn = get_db()
    now = int(time.time())
    conn.execute(
        "DELETE FROM AuthToken WHERE expires_at <= ?", (now,)
    )
    conn.execute(
        "INSERT INTO AuthToken (user_id, token_hash, expires_at)"
        " VALUES (?, ?, ?)",
        (user_id, hash_token(token), now + TOKEN_TTL_SECONDS),
    )
    conn.commit()
    return token


def resolve_token(token):
    """Return the user id of a valid, unexpired token, else None."""
    if not token:
        return None
    conn = get_db()
    row = conn.execute(
        "SELECT user_id FROM AuthToken"
        " WHERE token_hash = ? AND expires_at > ?",
        (hash_token(token), int(time.time())),
    ).fetchone()
    if row is None:
        return None
    return row["user_id"]


def revoke_token(token):
    conn = get_db()
    conn.execute(
        "DELETE FROM AuthToken WHERE token_hash = ?",
        (hash_token(token),),
    )
    conn.commit()


def bearer_token():
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    return auth_header.split(" ", 1)[1].strip()


def user_for_token(token):
    user_id = resolve_token(token)
    if user_id is None:
        return None
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM \"User\" WHERE id = ?", (user_id,)
    ).fetchone()
    if row is None:
        return None
    return row_to_dict(row)


def get_current_user():
    token = bearer_token()
    if token is None:
        raise APIError(401, "Missing or invalid Authorization header")
    user = user_for_token(token)
    if user is None:
        raise APIError(401, "Invalid token")
    return user


def token_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        g.current_user = get_current_user()
        return view(*args, **kwargs)
    return wrapped


def set_session_cookie(response, token):
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=TOKEN_TTL_SECONDS,
        httponly=True,
        samesite="Lax",
        secure=os.environ.get("IDLE_SHARE_COOKIE_SECURE") == "1",
        path="/",
    )


def clear_session_cookie(response):
    response.delete_cookie(COOKIE_NAME, path="/")


def register_user(username, email, password):
    conn = get_db()
    if conn.execute(
        "SELECT 1 FROM \"User\" WHERE username = ?", (username,)
    ).fetchone():
        raise APIError(409, "Username already exists")
    if conn.execute(
        "SELECT 1 FROM \"User\" WHERE email = ?", (email,)
    ).fetchone():
        raise APIError(409, "Email already exists")
    conn.execute(
        "INSERT INTO \"User\" (username, email, password)"
        " VALUES (?, ?, ?)",
        (username, email, hash_password(password)),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM \"User\" WHERE username = ?", (username,)
    ).fetchone()
    return row_to_dict(row)


def login_user(username, password):
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM \"User\" WHERE username = ?", (username,)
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


@auth_bp.route("/logout", methods=["POST"])
def logout():
    token = bearer_token()
    if token is None or resolve_token(token) is None:
        raise APIError(401, "Invalid token")
    revoke_token(token)
    return jsonify({"logged_out": True})
