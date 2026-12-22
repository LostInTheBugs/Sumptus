"""Household password tests."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import auth, db
from app.main import app

PASSWORD = "correct horse"


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "auth.db"))
    monkeypatch.setenv("UPDATE_CHECK", "0")
    monkeypatch.delenv("PASSWORD_PROTECTION", raising=False)
    monkeypatch.delenv("SUMPTUS_DEPLOY", raising=False)
    monkeypatch.setattr(auth, "SCRYPT", {"n": 2 ** 4, "r": 8, "p": 1})
    auth._failures.clear()
    db.init_db()

    def new_device():
        return TestClient(app)
    return new_device


def _set(c, new, current=""):
    return c.put("/api/auth/password", json={"current": current, "new": new})


def test_open_by_default(api):
    c = api()
    assert c.get("/api/auth").json() == {"supported": True, "enabled": False, "authenticated": True}
    assert c.get("/api/members").status_code == 200


def test_every_api_route_is_protected(api):
    assert _set(api(), PASSWORD).status_code == 200
    stranger, checked = api(), 0
    for route in app.routes:
        path = getattr(route, "path", "")
        if not path.startswith("/api") or path in auth.PUBLIC_PATHS:
            continue
        for method in route.methods - {"HEAD"}:
            r = stranger.request(method, path.replace("{", "").replace("}", ""), json={})
            assert r.status_code == 401, (method, path)
            checked += 1
    assert checked > 25
    assert stranger.get("/api/health").status_code == 200
    assert stranger.get("/").status_code == 200


def test_login_logout(api):
    owner, phone = api(), api()
    _set(owner, PASSWORD)
    assert owner.get("/api/members").status_code == 200     # stays signed in
    assert phone.post("/api/auth/login", json={"password": "nope nope"}).status_code == 403
    r = phone.post("/api/auth/login", json={"password": PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "secure" not in cookie
    assert phone.get("/api/members").status_code == 200
    token = phone.cookies[auth.COOKIE]
    phone.post("/api/auth/logout")
    assert phone.get("/api/members").status_code == 401
    assert api().get("/api/members", headers={"Cookie": f"{auth.COOKIE}={token}"}).status_code == 401


def test_cookie_is_secure_behind_https(api):
    _set(api(), PASSWORD)
    r = api().post("/api/auth/login", json={"password": PASSWORD}, headers={"X-Forwarded-Proto": "https"})
    assert "secure" in r.headers["set-cookie"].lower()


def test_change_closes_other_sessions(api):
    owner, phone = api(), api()
    _set(owner, PASSWORD)
    phone.post("/api/auth/login", json={"password": PASSWORD})
    assert _set(owner, "another one", "wrong pass").status_code == 403
    assert _set(owner, "short", PASSWORD).status_code == 422
    assert _set(owner, "another one", PASSWORD).status_code == 200
    assert owner.get("/api/members").status_code == 200
    assert phone.get("/api/members").status_code == 401


def test_remove(api):
    owner = api()
    _set(owner, PASSWORD)
    assert _set(owner, "").status_code == 403
    assert _set(owner, "", PASSWORD).json()["enabled"] is False
    assert api().get("/api/members").status_code == 200


def test_expired_session(api):
    owner = api()
    _set(owner, PASSWORD)
    with db.get_conn() as conn:
        conn.execute("UPDATE sessions SET expires_at = 1")
    assert owner.get("/api/members").status_code == 401


def test_guessing_is_slowed_down(api, monkeypatch):
    _set(api(), PASSWORD)
    c = api()
    codes = [c.post("/api/auth/login", json={"password": f"guess {i}"}).status_code for i in range(6)]
    assert codes == [403] * 5 + [429]
    assert c.post("/api/auth/login", json={"password": PASSWORD}).status_code == 429
    monkeypatch.setattr(auth, "LOCK_SECONDS", 0)
    assert c.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200


def test_backup_never_contains_nor_replaces_the_password(api):
    owner = api()
    owner.post("/api/members", json={"name": "Eve"})
    _set(owner, PASSWORD)
    with db.get_conn() as conn:
        stored = auth._stored_hash(conn)
    data = owner.get("/api/export").json()
    assert "scrypt" not in json.dumps(data) and "scrypt" not in owner.get("/api/settings").text
    data["settings"][auth.PASSWORD_KEY] = "evil"
    assert owner.post("/api/import", json=data).status_code == 200
    with db.get_conn() as conn:
        assert auth._stored_hash(conn) == stored
    assert api().get("/api/members").status_code == 401


@pytest.mark.parametrize("var,value", [("PASSWORD_PROTECTION", "0"), ("SUMPTUS_DEPLOY", "desktop")])
def test_unsupported(api, monkeypatch, var, value):
    monkeypatch.setenv(var, value)
    c = api()
    assert c.get("/api/auth").json()["supported"] is False
    assert _set(c, PASSWORD).status_code == 403
    assert c.get("/api/members").status_code == 200


def test_reset_command(api):
    _set(api(), PASSWORD)
    env = {**os.environ, "DB_PATH": db.DB_PATH}
    out = subprocess.run([sys.executable, "-m", "app.auth", "reset"], env=env, capture_output=True,
                         text=True, cwd=Path(__file__).resolve().parents[1])
    assert out.returncode == 0, out.stderr
    assert api().get("/api/members").status_code == 200


def test_real_hash_strength():
    h = auth.hash_password(PASSWORD)
    assert h.startswith("scrypt$32768$8$3$")
    assert auth.verify_password(PASSWORD, h) and not auth.verify_password("other", h)
