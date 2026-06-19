import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Cookie, Depends, Response
from pydantic import BaseModel

from core.database import execute, one
from core.security import COOKIE_NAME, create_session, current_user, delete_session, hash_password, public_user, role_home, verify_password


router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterPayload(BaseModel):
    fullName: str = ""
    email: str = ""
    phone: str = ""
    role: str = "student"
    password: str = ""
    confirmPassword: str = ""
    website: str = ""


class LoginPayload(BaseModel):
    email: str = ""
    password: str = ""
    remember: bool = False


@router.post("/register", status_code=201)
async def register(payload: RegisterPayload, response: Response) -> dict:
    email = payload.email.strip().lower()
    role = "instructor" if payload.role == "instructor" else "student"
    if payload.website:
        return {"ok": False, "message": "Yeu cau khong hop le."}
    if len(payload.fullName.strip()) < 2 or not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email):
        response.status_code = 400
        return {"ok": False, "message": "Ho ten hoac email khong hop le."}
    if len(payload.password) < 8 or payload.password != payload.confirmPassword:
        response.status_code = 400
        return {"ok": False, "message": "Mat khau can toi thieu 8 ky tu va phai trung khop."}
    now = datetime.now(timezone.utc).isoformat()
    try:
        await execute(
            "INSERT INTO auth_users (public_id, full_name, email, phone, password_hash, role, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?)",
            (f"user_{uuid.uuid4().hex[:16]}", payload.fullName.strip(), email, payload.phone.strip() or None, hash_password(payload.password), role, now, now),
        )
    except Exception as error:
        if "unique" not in str(error).lower():
            raise
        response.status_code = 400
        return {"ok": False, "message": "Email nay da duoc dang ky."}
    user = await one("SELECT * FROM auth_users WHERE email = ?", (email,)) or {}
    token, max_age = await create_session(int(user["id"]), True)
    response.set_cookie(COOKIE_NAME, token, max_age=max_age, httponly=True, samesite="lax", path="/")
    return {"ok": True, "user": public_user(user), "redirectTo": role_home(role), "emailSent": False, "message": "Dang ky tai khoan thanh cong."}


@router.post("/login")
async def login(payload: LoginPayload, response: Response) -> dict:
    user = await one("SELECT * FROM auth_users WHERE email = ?", (payload.email.strip().lower(),))
    if not user or user["status"] != "active" or not verify_password(payload.password, user["password_hash"]):
        response.status_code = 401
        return {"ok": False, "message": "Email hoac mat khau khong dung."}
    await execute("UPDATE auth_users SET last_login_at = CURRENT_TIMESTAMP WHERE id = ?", (user["id"],))
    token, max_age = await create_session(int(user["id"]), payload.remember)
    response.set_cookie(COOKIE_NAME, token, max_age=max_age, httponly=True, samesite="lax", path="/")
    return {"ok": True, "user": public_user(user), "redirectTo": role_home(user["role"]), "message": "Dang nhap thanh cong."}


@router.get("/me")
async def me(user: dict = Depends(current_user)) -> dict:
    return {"ok": True, "user": public_user(user)}


@router.post("/logout")
async def logout(response: Response, sv_auth: str | None = Cookie(default=None)) -> dict:
    await delete_session(sv_auth)
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}
