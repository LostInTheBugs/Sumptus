"""Optional household password.

One shared password, off until someone sets it in the Settings page. Once set,
every /api route needs a session cookie, except the few in PUBLIC_PATHS.
The password hash never leaves the database: it is not part of the backups.

Forgotten password, from the server:  python -m app.auth reset
"""
import hashlib
import hmac
import os
import secrets
import sys
import threading
import time

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import db

COOKIE = "sumptus_session"
SESSION_SECONDS = 30 * 86400
PASSWORD_KEY = "password_hash"
# health is used by the host update script, before any login
PUBLIC_PATHS = {"/api/health", "/api/version", "/api/auth", "/api/auth/login", "/api/auth/logout"}

SCRYPT = {"n": 2 ** 15, "r": 8, "p": 3}   # 32 MB per hash
SCRYPT_MAXMEM = 64 * 1024 * 1024

MAX_FAILURES = 5       # per address, then every new try has to wait
LOCK_SECONDS = 60
MAX_TRACKED = 1000

_hash_lock = threading.Lock()   # one hash at a time: bounds memory and guessing
_failures: dict[str, tuple[int, float]] = {}


def supported() -> bool:
    """Not on desktop (the app only listens to its own computer) nor on servers
    that opted out, such as the public demo, where a visitor could lock it."""
    off = os.environ.get("PASSWORD_PROTECTION", "1").strip().lower() in ("0", "false", "no", "off")
    return not off and os.environ.get("SUMPTUS_DEPLOY") != "desktop"


# ---------- password ----------

def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p,
                          maxmem=SCRYPT_MAXMEM, dklen=32)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, **SCRYPT)
    return "scrypt${n}${r}${p}$".format(**SCRYPT) + f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, n, r, p, salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p)),
                               bytes.fromhex(digest))


def _stored_hash(conn) -> str | None:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (PASSWORD_KEY,)).fetchone()
    return row["value"] if row else None


def check_password(client: str, password: str, stored: str) -> None:
    """Raises 403 (wrong) or 429 (too many tries)."""
    with _hash_lock:
        now = time.monotonic()
        count, last = _failures.get(client, (0, 0.0))
        if count and now - last >= LOCK_SECONDS:
            count = 0
        if count >= MAX_FAILURES:
            wait = int(LOCK_SECONDS - (now - last)) + 1
            raise HTTPException(429, f"Trop d'essais, réessayez dans {wait} secondes",
                                headers={"Retry-After": str(wait)})
        if verify_password(password, stored):
            _failures.pop(client, None)
            return
        if client not in _failures and len(_failures) >= MAX_TRACKED:
            _failures.pop(next(iter(_failures)))
        _failures[client] = (count + 1, now)
    raise HTTPException(403, "Mot de passe incorrect")


# ---------- sessions (only the hash of the cookie is stored) ----------

def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _open_session(conn, request: Request, response: Response) -> None:
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
    conn.execute("INSERT INTO sessions (token_hash, expires_at) VALUES (?, ?)",
                 (_token_hash(token), now + SESSION_SECONDS))
    https = "https" in (request.url.scheme, request.headers.get("x-forwarded-proto", ""))
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        samesite="lax", secure=https, path="/")


def session_state(token: str | None) -> tuple[bool, bool]:
    """(password required, request allowed)"""
    if not supported():
        return False, True
    conn = db.get_conn()
    try:
        if not _stored_hash(conn):
            return False, True
        ok = bool(token) and conn.execute(
            "SELECT 1 FROM sessions WHERE token_hash = ? AND expires_at > ?",
            (_token_hash(token), int(time.time()))).fetchone() is not None
        return True, ok
    finally:
        conn.close()


def install(app: FastAPI) -> None:
    """Protects every /api route, including the ones added later."""
    @app.middleware("http")
    async def require_session(request: Request, call_next):
        path = request.scope["path"]
        if path.startswith("/api") and path not in PUBLIC_PATHS:
            _, allowed = await run_in_threadpool(session_state, request.cookies.get(COOKIE))
            if not allowed:
                return JSONResponse({"detail": "Connexion requise"}, status_code=401)
        return await call_next(request)

    app.include_router(router)


# ---------- API ----------

class LoginIn(BaseModel):
    password: str = Field(max_length=200)


class PasswordIn(BaseModel):
    current: str = Field(default="", max_length=200)
    new: str = Field(default="", max_length=200)   # empty = remove the password


router = APIRouter(prefix="/api/auth")


def _client(request: Request) -> str:
    return request.client.host if request.client else "?"


@router.get("")
def auth_state(request: Request):
    enabled, allowed = session_state(request.cookies.get(COOKIE))
    return {"supported": supported(), "enabled": enabled, "authenticated": allowed}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response):
    conn = db.get_conn()
    try:
        stored = _stored_hash(conn) if supported() else None
        if stored:
            check_password(_client(request), body.password, stored)
            _open_session(conn, request, response)
            conn.commit()
    finally:
        conn.close()
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE)
    if token:
        conn = db.get_conn()
        try:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))
            conn.commit()
        finally:
            conn.close()
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.put("/password")
def set_password(body: PasswordIn, request: Request, response: Response):
    """Set, change or remove the password. Closes every other session."""
    if not supported():
        raise HTTPException(403, "Le mot de passe est désactivé sur ce serveur")
    if body.new and len(body.new) < 8:
        raise HTTPException(422, "Le mot de passe doit contenir au moins 8 caractères")
    conn = db.get_conn()
    try:
        stored = _stored_hash(conn)
        if stored:
            check_password(_client(request), body.current, stored)
        new_hash = None
        if body.new:
            with _hash_lock:
                new_hash = hash_password(body.new)
        conn.execute("BEGIN IMMEDIATE")
        if _stored_hash(conn) != stored:
            raise HTTPException(409, "Le mot de passe vient d'être modifié ailleurs")
        conn.execute("DELETE FROM sessions")
        if new_hash:
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                         (PASSWORD_KEY, new_hash))
            _open_session(conn, request, response)
        else:
            conn.execute("DELETE FROM settings WHERE key = ?", (PASSWORD_KEY,))
            response.delete_cookie(COOKIE, path="/")
        conn.commit()
    finally:
        conn.close()
    return {"supported": True, "enabled": bool(new_hash), "authenticated": True}


def reset() -> None:
    db.init_db()
    conn = db.get_conn()
    try:
        conn.execute("DELETE FROM settings WHERE key = ?", (PASSWORD_KEY,))
        conn.execute("DELETE FROM sessions")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    if sys.argv[1:] != ["reset"]:
        sys.exit("usage: python -m app.auth reset")
    reset()
    print("Password removed: Sumptus is open again. Set a new one in the Settings page.")
