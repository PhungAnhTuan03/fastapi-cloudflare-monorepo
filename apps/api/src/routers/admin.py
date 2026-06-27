from fastapi import APIRouter, Depends, HTTPException, Query

from core.database import all_rows, execute, one
from core.security import current_user


router = APIRouter(prefix="/api/admin", tags=["admin"])


def require_admin(user: dict) -> None:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Unauthorized")


async def count(sql: str, params: tuple = ()) -> int:
    row = await one(sql, params)
    return int((row or {}).get("value", 0))


@router.get("/overview")
async def overview(user: dict = Depends(current_user)) -> dict:
    require_admin(user)
    stats = {
        "totalUsers": await count("SELECT COUNT(*) value FROM auth_users"),
        "totalStudents": await count("SELECT COUNT(*) value FROM auth_users WHERE role = 'student'"),
        "totalInstructors": await count("SELECT COUNT(*) value FROM auth_users WHERE role = 'instructor'"),
        "totalAdmins": await count("SELECT COUNT(*) value FROM auth_users WHERE role = 'admin'"),
        "totalLeads": await count("SELECT COUNT(*) value FROM business_leads"),
        "newLeads": await count("SELECT COUNT(*) value FROM business_leads WHERE status = 'new'"),
        "wonLeads": await count("SELECT COUNT(*) value FROM business_leads WHERE status = 'won'"),
        "totalCourses": await count("SELECT COUNT(*) value FROM instructor_courses"),
        "publishedCourses": await count("SELECT COUNT(*) value FROM instructor_courses WHERE status = 'published'"),
        "draftCourses": await count("SELECT COUNT(*) value FROM instructor_courses WHERE status = 'draft'"),
        "totalPurchases": await count("SELECT COUNT(*) value FROM course_purchases WHERE status = 'active'"),
        "totalRevenue": await count("SELECT COALESCE(SUM(amount), 0) value FROM course_purchases WHERE status = 'active'"),
    }
    return {"ok": True, "data": {"stats": stats}}


@router.get("/users")
async def users(role: str = "", q: str = "", limit: int = Query(default=50, ge=1, le=100), user: dict = Depends(current_user)) -> dict:
    require_admin(user)
    where: list[str] = []
    params: list = []
    if role:
        where.append("role = ?")
        params.append(role)
    if q:
        where.append("(full_name LIKE ? OR email LIKE ? OR phone LIKE ?)")
        params.extend([f"%{q}%"] * 3)
    clause = f"WHERE {' AND '.join(where)}" if where else ""
    rows = await all_rows(f"SELECT public_id, full_name, email, phone, role, status, created_at FROM auth_users {clause} ORDER BY created_at DESC LIMIT ?", tuple(params + [min(limit, 100)]))
    return {"ok": True, "users": rows}


@router.patch("/users")
async def patch_user(payload: dict, user: dict = Depends(current_user)) -> dict:
    require_admin(user)
    public_id = str(payload.get("publicId", ""))
    target = await one("SELECT id FROM auth_users WHERE public_id = ?", (public_id,))
    if not target:
        raise HTTPException(status_code=404, detail="Khong tim thay nguoi dung.")
    if payload.get("role") in {"student", "instructor", "admin"}:
        await execute("UPDATE auth_users SET role = ?, updated_at = CURRENT_TIMESTAMP WHERE public_id = ?", (payload["role"], public_id))
    if payload.get("status") in {"active", "suspended", "disabled"}:
        await execute("UPDATE auth_users SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE public_id = ?", (payload["status"], public_id))
    return {"ok": True, "message": "Da cap nhat nguoi dung."}


COURSE_LIST_SQL = """SELECT c.public_id, c.title, c.price, c.status, c.created_at,
    u.full_name AS instructor_name, COALESCE(p.purchase_count, 0) AS purchase_count,
    COALESCE(p.revenue, 0) AS revenue
    FROM instructor_courses c JOIN auth_users u ON u.id = c.instructor_id
    LEFT JOIN (SELECT course_id, COUNT(*) purchase_count, COALESCE(SUM(amount), 0) revenue
    FROM course_purchases WHERE status = 'active' GROUP BY course_id) p ON p.course_id = c.id"""


@router.get("/courses")
async def courses(status: str = "", q: str = "", limit: int = Query(default=50, ge=1, le=100), user: dict = Depends(current_user)) -> dict:
    require_admin(user)
    where: list[str] = []
    params: list = []
    if status:
        where.append("c.status = ?")
        params.append(status)
    if q:
        where.append("(c.title LIKE ? OR c.description LIKE ? OR u.full_name LIKE ?)")
        params.extend([f"%{q}%"] * 3)
    clause = f" WHERE {' AND '.join(where)}" if where else ""
    rows = await all_rows(f"{COURSE_LIST_SQL}{clause} ORDER BY c.created_at DESC LIMIT ?", tuple(params + [min(limit, 100)]))
    return {"ok": True, "courses": rows}


@router.patch("/courses")
async def patch_course(payload: dict, user: dict = Depends(current_user)) -> dict:
    require_admin(user)
    public_id = str(payload.get("publicId", ""))
    status = str(payload.get("status", ""))
    if status not in {"draft", "published", "archived", "rejected"}:
        raise HTTPException(status_code=400, detail="Trang thai khong hop le.")
    await execute("UPDATE instructor_courses SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE public_id = ?", (status, public_id))
    return {"ok": True, "message": "Da cap nhat khoa hoc."}


@router.get("/leads")
async def leads(status: str = "", q: str = "", limit: int = Query(default=50, ge=1, le=100), user: dict = Depends(current_user)) -> dict:
    require_admin(user)
    where: list[str] = []
    params: list = []
    if status:
        where.append("status = ?")
        params.append(status)
    if q:
        where.append("(full_name LIKE ? OR phone LIKE ? OR email LIKE ? OR course_slug LIKE ?)")
        params.extend([f"%{q}%"] * 4)
    clause = f"WHERE {' AND '.join(where)}" if where else ""
    rows = await all_rows(f"SELECT public_id, full_name, phone, email, course_slug, location_slug, status, assigned_to, created_at FROM business_leads {clause} ORDER BY created_at DESC LIMIT ?", tuple(params + [min(limit, 100)]))
    return {"ok": True, "leads": rows}


@router.patch("/leads")
async def patch_lead(payload: dict, user: dict = Depends(current_user)) -> dict:
    require_admin(user)
    public_id = str(payload.get("publicId", ""))
    lead = await one("SELECT id FROM business_leads WHERE public_id = ?", (public_id,))
    if not lead:
        raise HTTPException(status_code=404, detail="Khong tim thay lead.")
    if payload.get("status") not in {None, "new", "contacted", "consulting", "scheduled", "qualified", "won", "lost"}:
        raise HTTPException(status_code=400, detail="Trang thai lead khong hop le.")
    await execute("UPDATE business_leads SET status = COALESCE(?, status), assigned_to = ?, updated_at = CURRENT_TIMESTAMP WHERE public_id = ?", (payload.get("status"), payload.get("assignedTo") or None, public_id))
    if payload.get("note"):
        await execute("INSERT INTO business_lead_events (lead_id, event_type, note, actor_id) VALUES (?, 'admin_update', ?, ?)", (lead["id"], str(payload["note"]), user["public_id"]))
    return {"ok": True, "message": "Da cap nhat lead."}
