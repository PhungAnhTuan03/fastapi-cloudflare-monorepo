import os
import re
import uuid
import mimetypes
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile

from core.database import API_ROOT, execute, runtime_env
from core.rate_limit import enforce_rate_limit
from core.security import current_user


router = APIRouter(prefix="/api", tags=["public"])
media_router = APIRouter(tags=["media"])
ALLOWED_UPLOAD_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif", "application/pdf"}
MAX_UPLOAD_SIZE = 10 * 1024 * 1024


@router.post("/contact")
async def contact(request: Request) -> dict:
    await enforce_rate_limit(request, "contact", 8, 600)
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        payload = await request.json()
    else:
        raw = (await request.body()).decode("utf-8")
        payload = {key: values[-1] for key, values in parse_qs(raw, keep_blank_values=True).items()}

    name = str(payload.get("name", "")).strip()
    email = str(payload.get("email", "")).strip().lower()
    phone = str(payload.get("phone", "")).strip()
    subject = str(payload.get("subject", "")).strip()
    message = str(payload.get("message", "")).strip()

    if str(payload.get("website", "")).strip():
        return {"ok": True, "message": "Thong tin da duoc ghi nhan.", "emailSent": False}
    if not email or not message or len(message) > 5000:
        raise HTTPException(status_code=400, detail="Email va noi dung hop le la bat buoc.")
    if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email):
        raise HTTPException(status_code=400, detail="Email khong hop le.")

    result = await execute(
        "INSERT INTO contacts (name, email, phone, subject, message, ip_address, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (name or None, email, phone or None, subject or None, message, request.client.host if request.client else "unknown", datetime.now(timezone.utc).isoformat()),
    )
    contact_id = result.get("last_row_id") or result.get("meta", {}).get("last_row_id")
    return {
        "ok": True,
        "id": contact_id,
        "emailSent": False,
        "message": "Da ghi nhan thong tin. Tu van vien se lien he trong thoi gian som nhat.",
    }


@router.post("/upload", status_code=201)
async def upload(file: UploadFile, request: Request, user: dict = Depends(current_user)) -> dict:
    await enforce_rate_limit(request, f"upload:{user['id']}", 20, 600)
    if file.content_type not in ALLOWED_UPLOAD_TYPES:
        raise HTTPException(status_code=415, detail="Dinh dang khong duoc phep")
    content = await file.read(MAX_UPLOAD_SIZE + 1)
    if len(content) > MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=413, detail="File qua lon (max 10MB)")

    extension = Path(file.filename or "upload.bin").suffix.lower() or ".bin"
    now = datetime.now(timezone.utc)
    key = f"uploads/{now.year}/{now.month:02d}/{uuid.uuid4().hex}{extension}"
    env = runtime_env()
    if env is not None and hasattr(env, "MEDIA"):
        await env.MEDIA.put(key, content, {"httpMetadata": {"contentType": file.content_type}})
        site_url = str(request.base_url).rstrip("/")
    else:
        upload_root = Path(os.getenv("APP_UPLOAD_DIR", str(API_ROOT.parent / "web" / "public")))
        destination = upload_root / key
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        site_url = str(request.base_url).rstrip("/")
    return {"success": True, "url": f"{site_url}/media/{key}", "key": key}


@media_router.get("/media/{key:path}")
async def media(key: str) -> Response:
    if not key or ".." in Path(key).parts:
        raise HTTPException(status_code=404, detail="Khong tim thay file")

    env = runtime_env()
    if env is not None and hasattr(env, "MEDIA"):
        stored = await env.MEDIA.get(key)
        if stored is None:
            raise HTTPException(status_code=404, detail="Khong tim thay file")
        content = bytes(await stored.arrayBuffer())
        metadata = getattr(stored, "httpMetadata", None)
        content_type = metadata.get("contentType") if isinstance(metadata, dict) else getattr(metadata, "contentType", None) if metadata else None
        headers = {
            "Cache-Control": "public, max-age=31536000, immutable",
            "ETag": str(getattr(stored, "httpEtag", "")),
        }
        return Response(content, media_type=content_type or "application/octet-stream", headers=headers)

    upload_root = Path(os.getenv("APP_UPLOAD_DIR", str(API_ROOT.parent / "web" / "public"))).resolve()
    source = (upload_root / key).resolve()
    if upload_root not in source.parents or not source.is_file():
        raise HTTPException(status_code=404, detail="Khong tim thay file")
    return Response(
        source.read_bytes(),
        media_type=mimetypes.guess_type(source.name)[0] or "application/octet-stream",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )
