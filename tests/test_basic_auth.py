import base64

import pytest

from app import create_app


def test_no_token_file_no_auth(app, client):
    resp = client.get("/")
    assert resp.status_code == 200


def test_basic_auth_missing_header_returns_401(
    app, client, monkeypatch, tmp_path
):
    token_file = tmp_path / "token.txt"
    token_file.write_text("secret\n")
    monkeypatch.setenv("IDLE_SHARE_TOKEN_FILE", str(token_file))
    monkeypatch.setenv("IDLE_SHARE_USER", "idle")
    app2 = create_app({
        "DATABASE": str(tmp_path / "db.sqlite"),
        "TESTING": True,
    })
    client2 = app2.test_client()
    resp = client2.get("/")
    assert resp.status_code == 401
    assert resp.headers["WWW-Authenticate"] == (
        'Basic realm="idle-share-v2"'
    )


def test_basic_auth_wrong_credentials_401(
    app, client, monkeypatch, tmp_path
):
    token_file = tmp_path / "token.txt"
    token_file.write_text("secret\n")
    monkeypatch.setenv("IDLE_SHARE_TOKEN_FILE", str(token_file))
    monkeypatch.setenv("IDLE_SHARE_USER", "idle")
    app2 = create_app({
        "DATABASE": str(tmp_path / "db.sqlite"),
        "TESTING": True,
    })
    client2 = app2.test_client()
    creds = base64.b64encode(b"idle:wrong").decode()
    resp = client2.get(
        "/", headers={"Authorization": "Basic " + creds}
    )
    assert resp.status_code == 401


def test_basic_auth_correct_credentials_allowed(
    app, client, monkeypatch, tmp_path
):
    token_file = tmp_path / "token.txt"
    token_file.write_text("secret\n")
    monkeypatch.setenv("IDLE_SHARE_TOKEN_FILE", str(token_file))
    monkeypatch.setenv("IDLE_SHARE_USER", "idle")
    app2 = create_app({
        "DATABASE": str(tmp_path / "db.sqlite"),
        "TESTING": True,
    })
    client2 = app2.test_client()
    creds = base64.b64encode(b"idle:secret").decode()
    resp = client2.get(
        "/", headers={"Authorization": "Basic " + creds}
    )
    assert resp.status_code == 200


def test_basic_auth_missing_token_file_raises(
    app, monkeypatch, tmp_path
):
    monkeypatch.setenv(
        "IDLE_SHARE_TOKEN_FILE", str(tmp_path / "missing.txt")
    )
    with pytest.raises(RuntimeError):
        create_app({
            "DATABASE": str(tmp_path / "db2.sqlite"),
            "TESTING": True,
        })
