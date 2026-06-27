import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from core.momo import CREATE_FIELDS, IPN_FIELDS, canonical, sign, verify


class MomoSignatureTests(unittest.TestCase):
    def test_create_signature_uses_documented_field_order(self):
        payload = {
            "partnerCode": "MOMO",
            "accessKey": "access",
            "requestId": "request-1",
            "amount": 150000,
            "orderId": "order-1",
            "orderInfo": "Khoa hoc",
            "redirectUrl": "https://web.example/return",
            "ipnUrl": "https://api.example/ipn",
            "requestType": "captureWallet",
            "extraData": "",
        }
        expected = (
            "accessKey=access&amount=150000&extraData=&ipnUrl=https://api.example/ipn&"
            "orderId=order-1&orderInfo=Khoa hoc&partnerCode=MOMO&"
            "redirectUrl=https://web.example/return&requestId=request-1&requestType=captureWallet"
        )
        self.assertEqual(canonical(payload, CREATE_FIELDS), expected)
        self.assertEqual(len(sign(payload, CREATE_FIELDS, "secret")), 64)

    def test_ipn_signature_rejects_tampered_amount(self):
        payload = {field: "" for field in IPN_FIELDS}
        payload.update({"accessKey": "access", "partnerCode": "MOMO", "orderId": "order-1", "amount": 100000, "resultCode": 0})
        payload["signature"] = sign(payload, IPN_FIELDS, "secret")
        self.assertTrue(verify(payload, IPN_FIELDS, "secret"))
        payload["amount"] = 1
        self.assertFalse(verify(payload, IPN_FIELDS, "secret"))


if __name__ == "__main__":
    unittest.main()
