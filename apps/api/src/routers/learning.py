import re
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core.database import all_rows, execute, one
from core.security import current_user


router = APIRouter(prefix="/api", tags=["learning"])


def require_instructor(user: dict) -> None:
    if user["role"] != "instructor":
        raise HTTPException(status_code=403, detail="Chi giang vien moi duoc thuc hien thao tac nay.")


class ProfilePayload(BaseModel):
    headline: str = ""
    bio: str = ""
    avatarUrl: str = ""
    expertise: str = ""
    websiteUrl: str = ""


@router.get("/profile")
async def get_profile(user: dict = Depends(current_user)) -> dict:
    profile = await one("SELECT * FROM user_profiles WHERE user_id = ?", (user["id"],)) or {}
    return {"ok": True, "profile": {**profile, "publicId": user["public_id"], "fullName": user["full_name"], "role": user["role"]}}


@router.patch("/profile")
async def update_profile(payload: ProfilePayload, user: dict = Depends(current_user)) -> dict:
    await execute(
        """INSERT INTO user_profiles (user_id, headline, bio, avatar_url, expertise, website_url)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET headline=excluded.headline, bio=excluded.bio,
            avatar_url=excluded.avatar_url, expertise=excluded.expertise, website_url=excluded.website_url,
            updated_at=CURRENT_TIMESTAMP""",
        (user["id"], payload.headline or None, payload.bio or None, payload.avatarUrl or None, payload.expertise or None, payload.websiteUrl or None),
    )
    return await get_profile(user)


class CoursePayload(BaseModel):
    title: str = ""
    description: str = ""
    price: int = 0
    status: str = "draft"
    coverUrl: str = ""


@router.get("/instructor/courses")
async def instructor_courses(user: dict = Depends(current_user)) -> dict:
    require_instructor(user)
    return {"ok": True, "courses": await all_rows("SELECT * FROM instructor_courses WHERE instructor_id = ? ORDER BY created_at DESC", (user["id"],))}


@router.post("/instructor/courses", status_code=201)
async def create_course(payload: CoursePayload, user: dict = Depends(current_user)) -> dict:
    require_instructor(user)
    if len(payload.title.strip()) < 3 or len(payload.description.strip()) < 10:
        raise HTTPException(status_code=400, detail="Ten hoac mo ta khoa hoc qua ngan.")
    public_id = f"course_{uuid.uuid4().hex[:16]}"
    slug = re.sub(r"[^a-z0-9]+", "-", payload.title.lower()).strip("-") + "-" + uuid.uuid4().hex[:6]
    await execute("INSERT INTO instructor_courses (public_id, instructor_id, title, slug, description, price, status, cover_url) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (public_id, user["id"], payload.title.strip(), slug, payload.description.strip(), max(0, payload.price), "published" if payload.status == "published" else "draft", payload.coverUrl or None))
    return {"ok": True, "course": await one("SELECT * FROM instructor_courses WHERE public_id = ?", (public_id,))}


@router.patch("/instructor/courses/{course_id}")
async def update_course(course_id: str, payload: dict, user: dict = Depends(current_user)) -> dict:
    require_instructor(user)
    status = "published" if payload.get("status") == "published" else "draft"
    existing = await one("SELECT id FROM instructor_courses WHERE public_id = ? AND instructor_id = ?", (course_id, user["id"]))
    if not existing:
        raise HTTPException(status_code=404, detail="Khong tim thay khoa hoc.")
    await execute("UPDATE instructor_courses SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE public_id = ? AND instructor_id = ?", (status, course_id, user["id"]))
    return {"ok": True, "course": await one("SELECT * FROM instructor_courses WHERE public_id = ?", (course_id,))}


class LessonPayload(BaseModel):
    title: str = ""
    content: str = ""
    sortOrder: int = 0


@router.post("/instructor/courses/{course_id}/lessons")
async def add_lesson(course_id: str, payload: LessonPayload, user: dict = Depends(current_user)) -> dict:
    require_instructor(user)
    course = await one("SELECT id FROM instructor_courses WHERE public_id = ? AND instructor_id = ?", (course_id, user["id"]))
    if not course:
        raise HTTPException(status_code=404, detail="Khong tim thay khoa hoc.")
    result = await execute("INSERT INTO course_lessons (course_id, title, content, sort_order) VALUES (?, ?, ?, ?)", (course["id"], payload.title, payload.content, payload.sortOrder))
    lesson_id = result.get("last_row_id") or result.get("meta", {}).get("last_row_id")
    return {"ok": True, "lesson": await one("SELECT * FROM course_lessons WHERE id = ?", (lesson_id,))}


@router.post("/instructor/courses/{course_id}/materials")
async def add_material(course_id: str, payload: dict, user: dict = Depends(current_user)) -> dict:
    require_instructor(user)
    course = await one("SELECT id FROM instructor_courses WHERE public_id = ? AND instructor_id = ?", (course_id, user["id"]))
    if not course:
        raise HTTPException(status_code=404, detail="Khong tim thay khoa hoc cua ban.")
    title = str(payload.get("title", "")).strip()
    file_url = str(payload.get("fileUrl", "")).strip()
    if not title or not file_url:
        raise HTTPException(status_code=400, detail="Can nhap tieu de va link tai lieu.")
    await execute(
        """INSERT INTO course_materials (course_id, title, file_url, file_type, sort_order)
        VALUES (?, ?, ?, ?, (SELECT COALESCE(MAX(sort_order), 0) + 1 FROM course_materials WHERE course_id = ?))""",
        (course["id"], title, file_url, str(payload.get("fileType", "")).strip() or None, course["id"]),
    )
    return {"ok": True, "message": "Da them tai lieu."}


@router.post("/instructor/coupons")
async def create_coupon(payload: dict, user: dict = Depends(current_user)) -> dict:
    require_instructor(user)
    code = str(payload.get("code", "")).strip().upper()
    course_public_id = str(payload.get("coursePublicId", "")).strip()
    if len(code) < 3:
        raise HTTPException(status_code=400, detail="Ma coupon can toi thieu 3 ky tu.")
    course = None
    if course_public_id:
        course = await one("SELECT id FROM instructor_courses WHERE public_id = ? AND instructor_id = ?", (course_public_id, user["id"]))
        if not course:
            raise HTTPException(status_code=404, detail="Khong tim thay khoa hoc cua ban.")
    try:
        await execute(
            "INSERT INTO coupons (code, course_id, instructor_id, discount_type, discount_value, max_redemptions, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (code, course["id"] if course else None, user["id"], "fixed" if payload.get("discountType") == "fixed" else "percent", max(0, int(payload.get("discountValue", 0))), payload.get("maxRedemptions"), payload.get("expiresAt") or None),
        )
    except Exception as error:
        if "unique" in str(error).lower():
            raise HTTPException(status_code=400, detail="Ma coupon da ton tai.") from error
        raise
    return {"ok": True, "message": "Da tao coupon."}


@router.get("/instructor/threads")
async def instructor_threads(user: dict = Depends(current_user)) -> dict:
    require_instructor(user)
    rows = await all_rows(
        """SELECT p.created_at, c.public_id AS course_public_id, c.title AS course_title,
        s.public_id AS student_public_id, s.full_name AS student_name,
        (SELECT body FROM private_messages m WHERE m.course_id = p.course_id
        AND m.student_id = p.student_id AND m.instructor_id = p.instructor_id
        ORDER BY m.created_at DESC LIMIT 1) AS last_message
        FROM course_purchases p JOIN instructor_courses c ON c.id = p.course_id
        JOIN auth_users s ON s.id = p.student_id
        WHERE p.instructor_id = ? AND p.status = 'active' ORDER BY p.created_at DESC""",
        (user["id"],),
    )
    return {"ok": True, "threads": rows}


@router.get("/student/courses")
async def student_courses(user: dict = Depends(current_user)) -> dict:
    rows = await all_rows("""SELECT c.*, p.created_at AS purchased_at FROM course_purchases p
        JOIN instructor_courses c ON c.id = p.course_id
        WHERE p.student_id = ? AND p.status = 'active' ORDER BY p.created_at DESC""", (user["id"],))
    return {"ok": True, "courses": rows}


@router.get("/cart")
async def get_cart(user: dict = Depends(current_user)) -> dict:
    items = await all_rows("""SELECT ci.id, c.public_id AS course_id, c.title, c.price, c.currency, c.cover_url
        FROM cart_items ci JOIN instructor_courses c ON c.id = ci.course_id
        WHERE ci.user_id = ? ORDER BY ci.created_at DESC""", (user["id"],))
    return {"ok": True, "items": items}


@router.post("/cart")
async def cart_action(payload: dict, user: dict = Depends(current_user)) -> dict:
    action = payload.get("action", "add")
    if action == "checkout":
        items = await all_rows("SELECT c.* FROM cart_items ci JOIN instructor_courses c ON c.id = ci.course_id WHERE ci.user_id = ?", (user["id"],))
        for course in items:
            await execute("INSERT OR IGNORE INTO course_purchases (student_id, course_id, instructor_id, amount, currency) VALUES (?, ?, ?, ?, ?)", (user["id"], course["id"], course["instructor_id"], course["price"], course["currency"]))
        await execute("DELETE FROM cart_items WHERE user_id = ?", (user["id"],))
        return {"ok": True, "count": len(items), "message": "Thanh toan thanh cong."}
    course = await one("SELECT id FROM instructor_courses WHERE public_id = ? AND status = 'published'", (payload.get("courseId", ""),))
    if not course:
        raise HTTPException(status_code=404, detail="Khong tim thay khoa hoc.")
    await execute("INSERT OR IGNORE INTO cart_items (user_id, course_id) VALUES (?, ?)", (user["id"], course["id"]))
    return await get_cart(user)


@router.delete("/cart/{item_id}")
async def remove_cart_item(item_id: int, user: dict = Depends(current_user)) -> dict:
    await execute("DELETE FROM cart_items WHERE id = ? AND user_id = ?", (item_id, user["id"]))
    return {"ok": True}


@router.get("/messages/{course_id}")
async def messages(course_id: str, studentId: str = "", user: dict = Depends(current_user)) -> dict:
    course = await one("SELECT * FROM instructor_courses WHERE public_id = ?", (course_id,))
    if not course:
        raise HTTPException(status_code=404, detail="Khong tim thay khoa hoc.")
    student_id = user["id"]
    if user["role"] == "instructor":
        if course["instructor_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Ban khong phu trach khoa hoc nay.")
        student = await one("SELECT id FROM auth_users WHERE public_id = ? AND role = 'student'", (studentId,))
        if not student:
            raise HTTPException(status_code=400, detail="Thieu hoc vien trong thread.")
        student_id = student["id"]
    purchase = await one("SELECT id FROM course_purchases WHERE course_id = ? AND student_id = ? AND status = 'active'", (course["id"], student_id))
    if not purchase and user["role"] != "instructor":
        raise HTTPException(status_code=403, detail="Ban can mua khoa hoc nay truoc khi nhan tin.")
    rows = await all_rows(
        """SELECT m.id, m.body, m.created_at, u.public_id AS sender_public_id,
        u.full_name AS sender_name, u.role AS sender_role FROM private_messages m
        JOIN auth_users u ON u.id = m.sender_id
        WHERE m.course_id = ? AND m.student_id = ? AND m.instructor_id = ? ORDER BY m.created_at""",
        (course["id"], student_id, course["instructor_id"]),
    )
    return {"ok": True, "course": course, "messages": rows}


@router.post("/messages/{course_id}")
async def send_message(course_id: str, payload: dict, user: dict = Depends(current_user)) -> dict:
    course = await one("SELECT * FROM instructor_courses WHERE public_id = ?", (course_id,))
    if not course:
        raise HTTPException(status_code=404, detail="Khong tim thay khoa hoc.")
    student_id = user["id"]
    if user["role"] == "instructor":
        student = await one("SELECT id FROM auth_users WHERE public_id = ? AND role = 'student'", (str(payload.get("studentPublicId", "")),))
        if not student:
            raise HTTPException(status_code=400, detail="Thieu hoc vien trong thread.")
        student_id = student["id"]
    purchase = await one("SELECT id FROM course_purchases WHERE course_id = ? AND student_id = ? AND status = 'active'", (course["id"], student_id))
    if not purchase:
        raise HTTPException(status_code=403, detail="Ban can mua khoa hoc nay truoc khi nhan tin.")
    body = str(payload.get("body", "")).strip()
    if not body:
        raise HTTPException(status_code=400, detail="Tin nhan khong duoc de trong.")
    await execute("INSERT INTO private_messages (course_id, student_id, instructor_id, sender_id, body) VALUES (?, ?, ?, ?, ?)", (course["id"], student_id, course["instructor_id"], user["id"], str(payload.get("body", "")).strip()))
    return {"ok": True, "message": "Da gui tin nhan."}
