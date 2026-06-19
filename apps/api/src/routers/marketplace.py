from fastapi import APIRouter, Depends, HTTPException

from core.database import all_rows, execute, one
from core.security import current_user, optional_user


router = APIRouter(prefix="/api", tags=["marketplace"])


COURSE_SELECT = """SELECT c.*, u.public_id AS instructor_public_id, u.full_name AS instructor_name,
    p.headline AS instructor_headline, p.avatar_url AS instructor_avatar_url
    FROM instructor_courses c JOIN auth_users u ON u.id = c.instructor_id
    LEFT JOIN user_profiles p ON p.user_id = u.id"""


@router.get("/marketplace/courses")
async def courses(q: str = "", instructor: str = "", minPrice: int | None = None, maxPrice: int | None = None, sort: str = "newest") -> dict:
    where = ["c.status = 'published'", "u.status = 'active'"]
    params: list = []
    if q:
        where.append("(c.title LIKE ? OR c.description LIKE ?)")
        params.extend([f"%{q}%", f"%{q}%"])
    if instructor:
        where.append("u.public_id = ?")
        params.append(instructor)
    if minPrice is not None:
        where.append("c.price >= ?")
        params.append(minPrice)
    if maxPrice is not None:
        where.append("c.price <= ?")
        params.append(maxPrice)
    order = "c.price ASC" if sort == "price-asc" else "c.price DESC" if sort == "price-desc" else "c.created_at DESC"
    rows = await all_rows(f"{COURSE_SELECT} WHERE {' AND '.join(where)} ORDER BY {order}", tuple(params))
    return {"ok": True, "courses": rows}


@router.get("/marketplace/courses/{course_id}")
async def course_detail(course_id: str, user: dict | None = Depends(optional_user)) -> dict:
    course = await one(f"{COURSE_SELECT} WHERE c.public_id = ? AND c.status = 'published' LIMIT 1", (course_id,))
    if not course:
        raise HTTPException(status_code=404, detail="Khong tim thay khoa hoc.")
    purchased = bool(user and await one("SELECT id FROM course_purchases WHERE student_id = ? AND course_id = ? AND status = 'active'", (user["id"], course["id"])))
    is_owner = bool(user and user["id"] == course["instructor_id"])
    can_view = purchased or is_owner
    lessons = await all_rows("SELECT id, title, content, sort_order FROM course_lessons WHERE course_id = ? AND status = 'published' ORDER BY sort_order", (course["id"],)) if can_view else []
    materials = await all_rows("SELECT id, title, file_url, file_type, sort_order FROM course_materials WHERE course_id = ? AND status = 'published' ORDER BY sort_order", (course["id"],)) if can_view else []
    return {"ok": True, "course": course, "canViewContent": can_view, "lessons": lessons, "materials": materials}


@router.post("/marketplace/courses/{course_id}/purchase")
async def purchase(course_id: str, user: dict = Depends(current_user)) -> dict:
    course = await one("SELECT * FROM instructor_courses WHERE public_id = ? AND status = 'published'", (course_id,))
    if not course:
        raise HTTPException(status_code=404, detail="Khong tim thay khoa hoc.")
    await execute("INSERT OR IGNORE INTO course_purchases (student_id, course_id, instructor_id, status, amount, currency) VALUES (?, ?, ?, 'active', ?, ?)", (user["id"], course["id"], course["instructor_id"], course["price"], course["currency"]))
    return {"ok": True, "course": course, "message": "Dang ky khoa hoc thanh cong."}
