import http.cookiejar
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path


BASE_URL = os.getenv("TEST_API_URL", "http://127.0.0.1:8793")
DB_PATH = Path(os.environ["APP_DB_PATH"])


class Client:
    def __init__(self):
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, method: str, path: str, payload=None, content_type="application/json"):
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            if content_type.startswith("application/json"):
                data = json.dumps(payload).encode()
            elif content_type.startswith("application/x-www-form-urlencoded"):
                data = urllib.parse.urlencode(payload).encode()
            else:
                data = payload
            headers["Content-Type"] = content_type
        request = urllib.request.Request(BASE_URL + path, data=data, headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=20)
        except urllib.error.HTTPError as error:
            response = error
        raw = response.read()
        if not raw:
            body = None
        else:
            text = raw.decode(errors="replace")
            try:
                body = json.loads(text)
            except json.JSONDecodeError:
                body = {"raw": text}
        return response.status, body


def expect(client: Client, method: str, path: str, statuses=(200,), payload=None, content_type="application/json"):
    status, body = client.request(method, path, payload, content_type)
    assert status in statuses, f"{method} {path}: expected {statuses}, got {status}: {body}"
    return body


def register(client: Client, email: str, role: str = "student") -> dict:
    body = expect(client, "POST", "/api/auth/register", (201,), {
        "fullName": f"Smoke {role}",
        "email": email,
        "password": "password123",
        "confirmPassword": "password123",
        "role": role,
    })
    assert body["ok"]
    return body["user"]


def multipart_file(name: str, content: bytes, mime: str):
    boundary = "----smoke" + uuid.uuid4().hex
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
        f"Content-Type: {mime}\r\n\r\n"
    ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def main() -> None:
    suffix = str(int(time.time()))
    public = Client()
    student = Client()
    instructor = Client()
    admin = Client()

    assert expect(public, "GET", "/health")["status"] == "ok"
    assert expect(public, "GET", "/")["service"] == "my-business-api"
    openapi = expect(public, "GET", "/openapi.json")

    expect(public, "POST", "/api/contact", (400,), payload={"email": "bad", "message": ""})

    contact = expect(public, "POST", "/api/contact", payload={
        "name": "Smoke Contact",
        "email": f"contact-{suffix}@example.com",
        "phone": "0912345678",
        "subject": "Tu van khoa hoc",
        "message": "Toi muon duoc tu van khoa hoc.",
    }, content_type="application/x-www-form-urlencoded")
    assert contact["ok"]

    lead = expect(public, "POST", "/api/business/leads", payload={
        "fullName": "Smoke Lead",
        "phone": "0912345678",
        "email": f"lead-{suffix}@example.com",
        "courseSlug": "tin-hoc-van-phong-thuc-hanh",
    })
    assert lead["ok"]
    expect(public, "GET", "/api/business/courses/tin-hoc-van-phong-thuc-hanh/cohorts")
    expect(public, "GET", "/api/business/certificates/verify?code=SV-TEST-001")
    expect(public, "GET", "/api/business/student-portal/link")

    student_user = register(student, f"student-{suffix}@example.com")
    instructor_user = register(instructor, f"instructor-{suffix}@example.com", "instructor")
    admin_user = register(admin, f"admin-{suffix}@example.com")
    with sqlite3.connect(DB_PATH) as db:
        db.execute("UPDATE auth_users SET role = 'admin' WHERE public_id = ?", (admin_user["public_id"],))
        db.commit()

    assert expect(student, "GET", "/api/auth/me")["ok"]
    expect(student, "PATCH", "/api/profile", payload={"headline": "Hoc vien smoke", "bio": "Regression test"})
    assert expect(student, "GET", "/api/profile")["profile"]["headline"] == "Hoc vien smoke"

    course_result = expect(instructor, "POST", "/api/instructor/courses", (201,), {
        "title": "FastAPI Smoke Course",
        "description": "Khoa hoc duoc tao boi bo kiem thu API day du.",
        "price": 250000,
        "status": "draft",
    })
    course_id = course_result["course"]["public_id"]
    expect(instructor, "GET", "/api/instructor/courses")
    expect(instructor, "PATCH", f"/api/instructor/courses/{course_id}", payload={"status": "published"})
    expect(instructor, "POST", f"/api/instructor/courses/{course_id}/lessons", payload={"title": "Bai 1", "content": "Noi dung bai hoc smoke"})
    expect(instructor, "POST", f"/api/instructor/courses/{course_id}/materials", payload={"title": "Tai lieu", "fileUrl": "https://example.com/material.pdf", "fileType": "pdf"})
    expect(instructor, "POST", "/api/instructor/coupons", payload={"code": f"SMOKE{suffix}", "coursePublicId": course_id, "discountType": "percent", "discountValue": 10})

    courses = expect(public, "GET", "/api/marketplace/courses?q=FastAPI%20Smoke")
    assert any(item["public_id"] == course_id for item in courses["courses"])
    locked = expect(public, "GET", f"/api/marketplace/courses/{course_id}")
    assert locked["canViewContent"] is False
    instructor_profile = expect(public, "GET", f"/api/profiles/{instructor_user['public_id']}")
    assert instructor_profile["profile"]["canViewFullProfile"] is False

    unauth_upload_body, unauth_upload_type = multipart_file("blocked.png", b"png", "image/png")
    expect(public, "POST", "/api/upload", (401,), unauth_upload_body, unauth_upload_type)

    expect(student, "POST", "/api/cart", payload={"courseId": course_id})
    cart = expect(student, "GET", "/api/cart")
    assert len(cart["items"]) == 1
    expect(student, "DELETE", f"/api/cart/{cart['items'][0]['id']}")
    expect(student, "POST", "/api/cart", payload={"courseId": course_id})
    expect(student, "POST", "/api/cart", (409,), payload={"action": "checkout"})
    expect(student, "POST", f"/api/marketplace/courses/{course_id}/purchase", (409,))
    expect(student, "POST", "/api/payments/momo/create", (503,), payload={"source": "course", "courseIds": [course_id]})
    with sqlite3.connect(DB_PATH) as db:
        purchase_count = db.execute("SELECT COUNT(*) FROM course_purchases WHERE student_id = (SELECT id FROM auth_users WHERE public_id = ?)", (student_user["public_id"],)).fetchone()[0]
        assert purchase_count == 0, "Failed or unverified payment must not grant course access"
        db.execute(
            """INSERT INTO course_purchases (student_id, course_id, instructor_id, status, amount, currency)
            SELECT s.id, c.id, c.instructor_id, 'active', c.price, c.currency
            FROM auth_users s, instructor_courses c WHERE s.public_id = ? AND c.public_id = ?""",
            (student_user["public_id"], course_id),
        )
        db.commit()
    assert expect(student, "GET", "/api/student/courses")["courses"]
    unlocked = expect(student, "GET", f"/api/marketplace/courses/{course_id}")
    assert unlocked["canViewContent"] and unlocked["lessons"] and unlocked["materials"]
    assert expect(student, "GET", f"/api/profiles/{instructor_user['public_id']}")["profile"]["canViewFullProfile"] is True

    expect(student, "POST", f"/api/messages/{course_id}", payload={"body": "Xin chao giang vien"})
    thread = expect(student, "GET", f"/api/messages/{course_id}")
    assert thread["course"]["public_id"] == course_id and thread["messages"]
    instructor_threads = expect(instructor, "GET", "/api/instructor/threads")
    assert instructor_threads["threads"]
    expect(instructor, "GET", f"/api/messages/{course_id}?studentId={student_user['public_id']}")
    expect(instructor, "POST", f"/api/messages/{course_id}", payload={"body": "Chao hoc vien", "studentPublicId": student_user["public_id"]})

    upload_body, upload_type = multipart_file("avatar.png", b"\x89PNG\r\n\x1a\nsmoke", "image/png")
    upload = expect(student, "POST", "/api/upload", (201,), upload_body, upload_type)
    assert upload["success"] and upload["key"].startswith("uploads/")
    media_status, _ = student.request("GET", f"/media/{upload['key']}")
    assert media_status == 200

    overview = expect(admin, "GET", "/api/admin/overview")
    assert overview["data"]["stats"]["totalUsers"] >= 3
    expect(admin, "GET", "/api/admin/users")
    expect(admin, "PATCH", "/api/admin/users", payload={"publicId": student_user["public_id"], "status": "active"})
    expect(admin, "GET", "/api/admin/courses")
    expect(admin, "PATCH", "/api/admin/courses", payload={"publicId": course_id, "status": "published"})
    leads = expect(admin, "GET", "/api/admin/leads")
    assert leads["leads"]
    expect(admin, "PATCH", "/api/admin/leads", payload={"publicId": lead["id"], "status": "contacted", "note": "Smoke update"})

    with sqlite3.connect(DB_PATH) as db:
        lead_id = db.execute("SELECT id FROM business_leads WHERE public_id = ?", (lead["id"],)).fetchone()[0]
    expect(admin, "GET", "/api/business/admin/leads")
    expect(admin, "PATCH", f"/api/business/admin/leads/{lead_id}", payload={"status": "qualified", "note": "Smoke qualified"})
    expect(admin, "POST", f"/api/business/admin/leads/{lead_id}/events", payload={"eventType": "note", "note": "Smoke event"})

    expect(student, "POST", "/api/auth/logout")
    expect(student, "GET", "/api/auth/me", (401,))

    tested = sum(len(methods) for methods in openapi["paths"].values())
    print(json.dumps({"ok": True, "openapi_operations": tested, "course_id": course_id, "lead_id": lead["id"]}))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"SMOKE FAILED: {error}", file=sys.stderr)
        raise
