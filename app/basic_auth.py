import base64
import hmac
import os

from flask import Response, request


def _unauthorized():
    resp = Response("Unauthorized", status=401)
    resp.headers["WWW-Authenticate"] = 'Basic realm="idle-share-v2"'
    return resp


def install_basic_auth(app):
    token_file = os.environ.get("IDLE_SHARE_TOKEN_FILE", "")
    if not token_file:
        return
    expected_user = os.environ.get("IDLE_SHARE_USER", "idle")
    try:
        with open(token_file, "r") as f:
            expected_password = f.readline().strip()
    except OSError as exc:
        raise RuntimeError(
            "IDLE_SHARE_TOKEN_FILE is not readable: %s" % exc
        )

    def check_auth():
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Basic "):
            return _unauthorized()
        try:
            encoded = auth.split(" ", 1)[1]
            decoded = base64.b64decode(encoded).decode("utf-8")
            user, _, password = decoded.partition(":")
        except Exception:
            return _unauthorized()
        if user != expected_user:
            return _unauthorized()
        if not hmac.compare_digest(password, expected_password):
            return _unauthorized()
        return None

    app.before_request(check_auth)
