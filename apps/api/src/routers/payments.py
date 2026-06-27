import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from core.database import all_rows, execute, execute_batch, one
from core.momo import IPN_FIELDS, credentials, create_payment, query_payment, verify
from core.rate_limit import enforce_rate_limit
from core.security import current_user


router = APIRouter(prefix="/api/payments", tags=["payments"])


class CreatePaymentPayload(BaseModel):
    courseIds: list[str] = Field(default_factory=list, max_length=20)
    source: str = Field(default="course", pattern="^(course|cart)$")


async def selected_courses(user_id: int, payload: CreatePaymentPayload) -> list[dict]:
    if payload.source == "cart":
        return await all_rows(
            """SELECT c.*, cp.discount_type, cp.discount_value FROM cart_items ci
            JOIN instructor_courses c ON c.id = ci.course_id LEFT JOIN coupons cp ON cp.id = ci.coupon_id
            WHERE ci.user_id = ? AND c.status = 'published' ORDER BY ci.created_at""",
            (user_id,),
        )
    ids = list(dict.fromkeys(item.strip() for item in payload.courseIds if item.strip()))
    if not ids:
        raise HTTPException(status_code=400, detail="Can chon it nhat mot khoa hoc.")
    placeholders = ",".join("?" for _ in ids)
    return await all_rows(
        f"SELECT * FROM instructor_courses WHERE public_id IN ({placeholders}) AND status = 'published'",
        tuple(ids),
    )


def payable_amount(course: dict) -> int:
    price = int(course["price"])
    discount = max(0, int(course.get("discount_value") or 0))
    if course.get("discount_type") == "fixed":
        return max(0, price - discount)
    if course.get("discount_type") == "percent":
        return max(0, round(price * (100 - min(discount, 100)) / 100))
    return price


@router.post("/momo/create", status_code=201)
async def create_momo_order(payload: CreatePaymentPayload, request: Request, user: dict = Depends(current_user)) -> dict:
    await enforce_rate_limit(request, f"payment:{user['id']}", 8, 600)
    if user["role"] != "student":
        raise HTTPException(status_code=403, detail="Chi hoc vien moi co the mua khoa hoc.")
    courses = await selected_courses(int(user["id"]), payload)
    if not courses:
        raise HTTPException(status_code=400, detail="Gio hang khong co khoa hoc hop le.")
    if any(int(course["instructor_id"]) == int(user["id"]) for course in courses):
        raise HTTPException(status_code=400, detail="Ban khong the mua khoa hoc cua chinh minh.")
    purchased = await all_rows(
        f"SELECT course_id FROM course_purchases WHERE student_id = ? AND status = 'active' AND course_id IN ({','.join('?' for _ in courses)})",
        tuple([user["id"]] + [course["id"] for course in courses]),
    )
    purchased_ids = {int(row["course_id"]) for row in purchased}
    courses = [course for course in courses if int(course["id"]) not in purchased_ids]
    if not courses:
        raise HTTPException(status_code=409, detail="Ban da so huu cac khoa hoc nay.")

    amount = sum(payable_amount(course) for course in courses)
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Don hang khong co gia tri thanh toan hop le.")
    public_id = f"pay_{uuid.uuid4().hex[:20]}"
    order_id = f"MB{uuid.uuid4().hex[:24]}"
    request_id = f"RQ{uuid.uuid4().hex[:24]}"
    result = await execute(
        """INSERT INTO payment_orders (public_id, user_id, provider_order_id, request_id, amount)
        VALUES (?, ?, ?, ?, ?)""",
        (public_id, user["id"], order_id, request_id, amount),
    )
    payment_id = result.get("last_row_id") or result.get("meta", {}).get("last_row_id")
    if not payment_id:
        payment = await one("SELECT id FROM payment_orders WHERE public_id = ?", (public_id,))
        payment_id = payment["id"] if payment else None
    if not payment_id:
        raise HTTPException(status_code=500, detail="Khong tao duoc don thanh toan.")
    await execute_batch([
        (
            "INSERT INTO payment_order_items (payment_order_id, course_id, instructor_id, amount, currency) VALUES (?, ?, ?, ?, ?)",
            (payment_id, course["id"], course["instructor_id"], payable_amount(course), course["currency"]),
        )
        for course in courses
    ])
    try:
        provider = await create_payment(order_id, request_id, amount, f"Thanh toan {len(courses)} khoa hoc My Business")
    except Exception as error:
        await execute("UPDATE payment_orders SET status = 'failed', provider_message = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (str(error)[:500], payment_id))
        raise HTTPException(status_code=503, detail="Khong ket noi duoc MoMo hoac MoMo chua duoc cau hinh.") from error
    if int(provider.get("resultCode", -1)) != 0 or not provider.get("payUrl"):
        await execute("UPDATE payment_orders SET status = 'failed', result_code = ?, provider_message = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (provider.get("resultCode"), str(provider.get("message", ""))[:500], payment_id))
        raise HTTPException(status_code=502, detail="MoMo tu choi tao giao dich.")
    return {"ok": True, "orderId": public_id, "payUrl": provider["payUrl"], "amount": amount, "message": "Da tao giao dich MoMo."}


@router.post("/momo/ipn")
async def momo_ipn(payload: dict) -> dict:
    try:
        partner_code, _, secret_key = credentials()
    except RuntimeError:
        raise HTTPException(status_code=503, detail="MoMo chua duoc cau hinh.")
    if str(payload.get("partnerCode", "")) != partner_code or not verify(payload, IPN_FIELDS, secret_key):
        raise HTTPException(status_code=400, detail="Chu ky MoMo khong hop le.")
    payment = await one("SELECT * FROM payment_orders WHERE provider_order_id = ?", (str(payload.get("orderId", "")),))
    if not payment or int(payload.get("amount", -1)) != int(payment["amount"]):
        raise HTTPException(status_code=400, detail="Don hang hoac so tien khong khop.")
    if payment["status"] == "paid":
        return {"resultCode": 0, "message": "Success"}
    if int(payload.get("resultCode", -1)) != 0:
        await execute("UPDATE payment_orders SET status = 'failed', result_code = ?, provider_message = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND status = 'pending'", (payload.get("resultCode"), str(payload.get("message", ""))[:500], payment["id"]))
        return {"resultCode": 0, "message": "Received"}

    try:
        checked = await query_payment(str(payment["provider_order_id"]))
    except Exception as error:
        raise HTTPException(status_code=503, detail="Chua doi soat duoc giao dich voi MoMo.") from error
    if (
        int(checked.get("resultCode", -1)) != 0
        or str(checked.get("orderId", "")) != str(payment["provider_order_id"])
        or int(checked.get("amount", -1)) != int(payment["amount"])
        or str(checked.get("transId", "")) != str(payload.get("transId", ""))
    ):
        raise HTTPException(status_code=409, detail="Ket qua doi soat MoMo khong khop.")

    items = await all_rows("SELECT * FROM payment_order_items WHERE payment_order_id = ?", (payment["id"],))
    now = datetime.now(timezone.utc).isoformat()
    statements = [
        (
            """INSERT INTO course_purchases (student_id, course_id, instructor_id, status, amount, currency)
            VALUES (?, ?, ?, 'active', ?, ?)
            ON CONFLICT(student_id, course_id) DO UPDATE SET status = 'active', amount = excluded.amount, currency = excluded.currency""",
            (payment["user_id"], item["course_id"], item["instructor_id"], item["amount"], item["currency"]),
        )
        for item in items
    ]
    statements.extend([
        (
            """UPDATE payment_orders SET status = 'paid', provider_transaction_id = ?, result_code = 0,
            provider_message = ?, paid_at = ?, updated_at = ? WHERE id = ? AND status = 'pending'""",
            (str(payload.get("transId", "")), str(payload.get("message", ""))[:500], now, now, payment["id"]),
        ),
        ("DELETE FROM cart_items WHERE user_id = ? AND course_id IN (SELECT course_id FROM payment_order_items WHERE payment_order_id = ?)", (payment["user_id"], payment["id"])),
    ])
    await execute_batch(statements)
    return {"resultCode": 0, "message": "Success"}


@router.get("/{payment_id}")
async def payment_status(payment_id: str, user: dict = Depends(current_user)) -> dict:
    payment = await one(
        "SELECT public_id, amount, currency, status, provider_transaction_id, created_at, paid_at FROM payment_orders WHERE public_id = ? AND user_id = ?",
        (payment_id, user["id"]),
    )
    if not payment:
        raise HTTPException(status_code=404, detail="Khong tim thay don thanh toan.")
    return {"ok": True, "payment": payment}
