import hashlib
import hmac
import os
from typing import Any

from core.database import runtime_env
from core.http_client import post_json


CREATE_FIELDS = (
    "accessKey", "amount", "extraData", "ipnUrl", "orderId", "orderInfo",
    "partnerCode", "redirectUrl", "requestId", "requestType",
)
QUERY_FIELDS = ("accessKey", "orderId", "partnerCode", "requestId")
IPN_FIELDS = (
    "accessKey", "amount", "extraData", "message", "orderId", "orderInfo",
    "orderType", "partnerCode", "payType", "requestId", "responseTime",
    "resultCode", "transId",
)


def setting(name: str, default: str = "") -> str:
    env = runtime_env()
    if env is not None and hasattr(env, name):
        return str(getattr(env, name))
    return os.getenv(name, default)


def canonical(payload: dict[str, Any], fields: tuple[str, ...]) -> str:
    return "&".join(f"{field}={payload.get(field, '')}" for field in fields)


def sign(payload: dict[str, Any], fields: tuple[str, ...], secret: str) -> str:
    return hmac.new(secret.encode(), canonical(payload, fields).encode(), hashlib.sha256).hexdigest()


def verify(payload: dict[str, Any], fields: tuple[str, ...], secret: str) -> bool:
    supplied = str(payload.get("signature", ""))
    return bool(supplied) and hmac.compare_digest(supplied, sign(payload, fields, secret))


def credentials() -> tuple[str, str, str]:
    partner_code = setting("MOMO_PARTNER_CODE")
    access_key = setting("MOMO_ACCESS_KEY")
    secret_key = setting("MOMO_SECRET_KEY")
    if not partner_code or not access_key or not secret_key:
        raise RuntimeError("MoMo chua duoc cau hinh credentials.")
    return partner_code, access_key, secret_key


async def create_payment(order_id: str, request_id: str, amount: int, order_info: str) -> dict:
    partner_code, access_key, secret_key = credentials()
    payload: dict[str, Any] = {
        "partnerCode": partner_code,
        "partnerName": setting("MOMO_PARTNER_NAME", "My Business"),
        "storeId": setting("MOMO_STORE_ID", "MyBusinessStore"),
        "requestId": request_id,
        "amount": amount,
        "orderId": order_id,
        "orderInfo": order_info,
        "redirectUrl": setting("MOMO_REDIRECT_URL", f"{setting('SITE_URL').rstrip('/')}/gio-hang"),
        "ipnUrl": setting("MOMO_IPN_URL"),
        "lang": "vi",
        "requestType": "captureWallet",
        "autoCapture": True,
        "extraData": "",
    }
    if not payload["ipnUrl"]:
        raise RuntimeError("MoMo chua duoc cau hinh MOMO_IPN_URL.")
    payload["accessKey"] = access_key
    payload["signature"] = sign(payload, CREATE_FIELDS, secret_key)
    outbound = {key: value for key, value in payload.items() if key != "accessKey"}
    return await post_json(setting("MOMO_API_URL", "https://test-payment.momo.vn/v2/gateway/api/create"), outbound)


async def query_payment(order_id: str) -> dict:
    partner_code, access_key, secret_key = credentials()
    request_id = f"query-{order_id}"
    payload = {"partnerCode": partner_code, "requestId": request_id, "orderId": order_id, "lang": "vi", "accessKey": access_key}
    payload["signature"] = sign(payload, QUERY_FIELDS, secret_key)
    outbound = {key: value for key, value in payload.items() if key != "accessKey"}
    return await post_json(setting("MOMO_QUERY_URL", "https://test-payment.momo.vn/v2/gateway/api/query"), outbound)
