import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from core.database import all_rows, execute, one
from core.rate_limit import enforce_rate_limit
from core.security import current_user


router = APIRouter(prefix="/api/business", tags=["business"])


class LeadPayload(BaseModel):
    fullName: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=30)
    email: str = Field(default="", max_length=254)
    courseSlug: str = Field(default="", max_length=160)
    locationSlug: str = Field(default="", max_length=160)
    preferredTime: str = Field(default="", max_length=120)
    message: str = Field(default="", max_length=5000)
    sourcePath: str = Field(default="", max_length=500)
    website: str = Field(default="", max_length=200)


def require_admin(user: dict) -> None:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Ban khong co quyen thuc hien thao tac nay.")


@router.post("/leads")
async def create_lead(payload: LeadPayload, request: Request) -> dict:
    await enforce_rate_limit(request, "business-lead", 8, 600)
    if payload.website:
        return {"ok": True, "id": "ignored"}
    if len(payload.fullName.strip()) < 2 or len(payload.phone.replace(" ", "")) < 9:
        raise HTTPException(status_code=400, detail="Vui long nhap ho ten va so dien thoai hop le.")
    public_id = f"lead_{uuid.uuid4().hex[:16]}"
    now = datetime.now(timezone.utc).isoformat()
    await execute(
        """INSERT INTO business_leads
            (public_id, full_name, phone, email, course_slug, location_slug, preferred_time, message, source_path, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'new', ?, ?)""",
        (public_id, payload.fullName.strip(), payload.phone.strip(), payload.email.strip() or None, payload.courseSlug or None, payload.locationSlug or None, payload.preferredTime or None, payload.message or None, payload.sourcePath or None, now, now),
    )
    return {"ok": True, "id": public_id, "message": "Da ghi nhan thong tin. Tu van vien se lien he trong thoi gian som nhat."}


@router.get("/courses/{slug}/cohorts")
async def cohorts(slug: str, location: str | None = None) -> dict:
    sql = "SELECT * FROM business_cohorts WHERE course_slug = ? AND status = 'open'"
    params: tuple = (slug,)
    if location:
        sql += " AND location_slug = ?"
        params = (slug, location)
    return {"ok": True, "cohorts": await all_rows(sql + " ORDER BY start_date", params)}


@router.get("/certificates/verify")
async def verify_certificate(code: str = Query(min_length=2)) -> dict:
    certificate = await one("SELECT * FROM business_certificates WHERE UPPER(code) = UPPER(?) LIMIT 1", (code.strip(),))
    return {"ok": True, "certificate": certificate}


@router.get("/student-portal/link")
async def student_portal() -> dict:
    link = await one("SELECT label, url FROM business_student_portal_links WHERE is_active = 1 ORDER BY is_primary DESC, id LIMIT 1")
    return {"ok": True, "link": link}


@router.get("/admin/leads")
async def admin_leads(status: str | None = None, limit: int = Query(default=100, ge=1, le=250), user: dict = Depends(current_user)) -> dict:
    require_admin(user)
    if status:
        leads = await all_rows("SELECT * FROM business_leads WHERE status = ? ORDER BY created_at DESC LIMIT ?", (status, min(limit, 250)))
    else:
        leads = await all_rows("SELECT * FROM business_leads ORDER BY created_at DESC LIMIT ?", (min(limit, 250),))
    return {"ok": True, "leads": leads}


class LeadUpdate(BaseModel):
    status: str = "new"
    assignedTo: str = ""
    note: str = ""


@router.patch("/admin/leads/{lead_id}")
async def update_lead(lead_id: int, payload: LeadUpdate, user: dict = Depends(current_user)) -> dict:
    require_admin(user)
    if payload.status not in {"new", "contacted", "consulting", "scheduled", "qualified", "won", "lost"}:
        raise HTTPException(status_code=400, detail="Trang thai lead khong hop le.")
    existing = await one("SELECT id FROM business_leads WHERE id = ?", (lead_id,))
    if not existing:
        raise HTTPException(status_code=404, detail="Khong tim thay lead.")
    await execute("UPDATE business_leads SET status = ?, assigned_to = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (payload.status, payload.assignedTo or None, lead_id))
    if payload.note:
        await execute("INSERT INTO business_lead_events (lead_id, event_type, note, actor_id) VALUES (?, 'note', ?, ?)", (lead_id, payload.note, user["public_id"]))
    return {"ok": True, "lead": await one("SELECT * FROM business_leads WHERE id = ?", (lead_id,))}


class LeadEvent(BaseModel):
    eventType: str = "note"
    note: str = ""


@router.post("/admin/leads/{lead_id}/events")
async def add_event(lead_id: int, payload: LeadEvent, user: dict = Depends(current_user)) -> dict:
    require_admin(user)
    await execute("INSERT INTO business_lead_events (lead_id, event_type, note, actor_id) VALUES (?, ?, ?, ?)", (lead_id, payload.eventType, payload.note, user["public_id"]))
    return {"ok": True}
