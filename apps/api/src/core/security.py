import base64
import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Cookie, HTTPException, Request

from core.database import one, runtime_env


COOKIE_NAME = "sv_auth"
_sessions: dict[str, tuple[int, datetime]] = {}


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)
    return "pbkdf2_sha256$100000$%s$%s" % (
        base64.b64encode(salt).decode(),
        base64.b64encode(digest).decode(),
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_text, expected = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_text), int(iterations))
        return hmac.compare_digest(base64.b64encode(digest).decode(), expected)
    except (ValueError, TypeError):
        return False


async def create_session(user_id: int, remember: bool = False) -> tuple[str, int]:
    token = secrets.token_urlsafe(32)
    max_age = 30 * 24 * 3600 if remember else 24 * 3600
    env = runtime_env()
    if env is not None and hasattr(env, "SESSION"):
        await env.SESSION.put(token, json.dumps({"user_id": user_id}), {"expirationTtl": max_age})
    else:
        _sessions[token] = (user_id, datetime.now(timezone.utc) + timedelta(seconds=max_age))
    return token, max_age


async def delete_session(token: str | None) -> None:
    if not token:
        return
    env = runtime_env()
    if env is not None and hasattr(env, "SESSION"):
        await env.SESSION.delete(token)
    else:
        _sessions.pop(token, None)


async def current_user(request: Request, sv_auth: str | None = Cookie(default=None)) -> dict:
    user_id: int | None = None
    env = runtime_env()
    if sv_auth and env is not None and hasattr(env, "SESSION"):
        raw = await env.SESSION.get(sv_auth)
        if raw:
            user_id = int(json.loads(str(raw))["user_id"])
    else:
        session = _sessions.get(sv_auth or "")
        if session and session[1] > datetime.now(timezone.utc):
            user_id = session[0]
    if user_id is None:
        raise HTTPException(status_code=401, detail="Ban can dang nhap.")
    user = await one("SELECT id, public_id, full_name, email, phone, role, status FROM auth_users WHERE id = ?", (user_id,))
    if not user or user["status"] != "active":
        raise HTTPException(status_code=401, detail="Phien dang nhap khong hop le.")
    return user


async def optional_user(request: Request, sv_auth: str | None = Cookie(default=None)) -> dict | None:
    try:
        return await current_user(request, sv_auth)
    except HTTPException:
        return None


def public_user(user: dict) -> dict:
    return {
        "id": user.get("public_id"),
        "public_id": user.get("public_id"),
        "fullName": user.get("full_name"),
        "full_name": user.get("full_name"),
        "email": user.get("email"),
        "phone": user.get("phone"),
        "role": user.get("role"),
        "status": user.get("status"),
    }


def role_home(role: str) -> str:
    return "/admin" if role == "admin" else "/giang-vien/dashboard" if role == "instructor" else "/hoc-vien/dashboard"


def cookie_options(request: Request) -> dict:
    forwarded_proto = request.headers.get("x-forwarded-proto", "")
    secure = request.url.scheme == "https" or forwarded_proto == "https"
    return {
        "httponly": True,
        "secure": secure,
        "samesite": "none" if secure else "lax",
        "path": "/",
    }
