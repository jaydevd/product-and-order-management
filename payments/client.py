import base64
import hashlib
import hmac
import json
from decimal import Decimal, ROUND_HALF_UP
from urllib import error, request

from django.conf import settings
from rest_framework import serializers


class RazorpayClientError(serializers.ValidationError):
    pass


def amount_to_subunits(amount: Decimal) -> int:
    normalized = (amount * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(normalized)


def amount_from_subunits(amount: int | None) -> Decimal:
    raw_amount = Decimal(amount or 0) / Decimal("100")
    return raw_amount.quantize(Decimal("0.01"))


class RazorpayClient:
    def __init__(self):
        self.base_url = settings.RAZORPAY_API_BASE_URL.rstrip("/")
        self.key_id = settings.RAZORPAY_KEY_ID
        self.key_secret = settings.RAZORPAY_KEY_SECRET

    def _build_headers(self) -> dict[str, str]:
        token = base64.b64encode(f"{self.key_id}:{self.key_secret}".encode("utf-8")).decode("utf-8")
        return {
            "Authorization": f"Basic {token}",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")

        http_request = request.Request(
            url=f"{self.base_url}{path}",
            data=data,
            headers=self._build_headers(),
            method=method.upper(),
        )

        try:
            with request.urlopen(http_request, timeout=30) as response:
                body = response.read().decode("utf-8")
        except error.HTTPError as exc:
            body = exc.read().decode("utf-8")
            try:
                payload = json.loads(body)
            except json.JSONDecodeError:
                payload = {"detail": body or "Razorpay request failed."}
            raise RazorpayClientError(payload)
        except error.URLError as exc:
            raise RazorpayClientError({"detail": f"Unable to reach Razorpay: {exc.reason}"})

        try:
            return json.loads(body)
        except json.JSONDecodeError as exc:
            raise RazorpayClientError({"detail": f"Invalid Razorpay response: {exc}"})

    def create_razorpay_order(self, amount: Decimal, receipt: str, notes: dict | None = None) -> dict:
        return self._request(
            "POST",
            "/v1/orders",
            {
                "amount": amount_to_subunits(amount),
                "currency": settings.RAZORPAY_CURRENCY,
                "receipt": receipt,
                "payment_capture": 1 if settings.RAZORPAY_PAYMENT_CAPTURE else 0,
                "notes": notes or {},
            },
        )

    def fetch_payment(self, payment_id: str) -> dict:
        return self._request("GET", f"/v1/payments/{payment_id}")

    def create_refund(
        self,
        payment_id: str,
        amount: Decimal,
        notes: dict | None = None,
        receipt: str | None = None,
    ) -> dict:
        payload = {
            "amount": amount_to_subunits(amount),
            "notes": notes or {},
        }
        if receipt:
            payload["receipt"] = receipt
        return self._request("POST", f"/v1/payments/{payment_id}/refund", payload)

    def verify_checkout_signature(self, order_id: str, payment_id: str, signature: str) -> bool:
        generated_signature = hmac.new(
            self.key_secret.encode("utf-8"),
            f"{order_id}|{payment_id}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(generated_signature, signature)

    def verify_webhook_signature(self, body: bytes, signature: str) -> bool:
        generated_signature = hmac.new(
            settings.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"),
            body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(generated_signature, signature)
