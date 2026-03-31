from decimal import Decimal

from django.conf import settings
from django.db import transaction
from rest_framework import serializers

from common.models import get_unix_timestamp
from orders.emailing import send_order_status_email
from orders.models import OrderStatus
from payments.client import RazorpayClient, amount_from_subunits
from payments.models import (
    PaymentMethod,
    PaymentOrder,
    PaymentOrderStatus,
    PaymentProvider,
    PaymentTransaction,
    PaymentTransactionStatus,
    PaymentWebhookEvent,
    RefundStatus,
    RefundTransaction,
)


def append_order_timeline(order, status_value: str):
    timeline = list(order.status_timeline or [])
    if timeline and timeline[-1]["status"] == status_value:
        return timeline
    timeline.append({"status": status_value, "timestamp": get_unix_timestamp()})
    return timeline


def refresh_payment_order_status(payment_order: PaymentOrder) -> PaymentOrder:
    if payment_order.payment_method == PaymentMethod.PAY_ON_DELIVERY:
        payment_order.status = PaymentOrderStatus.PAY_ON_DELIVERY
    elif payment_order.refunded_amount >= payment_order.amount and payment_order.refunded_amount > Decimal("0.00"):
        payment_order.status = PaymentOrderStatus.REFUNDED
    elif payment_order.refunded_amount > Decimal("0.00"):
        payment_order.status = PaymentOrderStatus.PARTIALLY_REFUNDED
    elif payment_order.paid_amount >= payment_order.amount:
        payment_order.status = PaymentOrderStatus.CAPTURED
    payment_order.last_synced_at = get_unix_timestamp()
    payment_order.save(update_fields=["status", "last_synced_at", "updated_at"])
    return payment_order


class PaymentService:
    def __init__(self, client: RazorpayClient | None = None):
        self.client = client or RazorpayClient()

    def initialize_order_payment(self, order, payment_method: str) -> PaymentOrder:
        provider = (
            PaymentProvider.PAY_ON_DELIVERY
            if payment_method == PaymentMethod.PAY_ON_DELIVERY
            else PaymentProvider.RAZORPAY
        )
        status = (
            PaymentOrderStatus.PAY_ON_DELIVERY
            if payment_method == PaymentMethod.PAY_ON_DELIVERY
            else PaymentOrderStatus.PENDING
        )
        payment_order = PaymentOrder.objects.create(
            order=order,
            provider=provider,
            payment_method=payment_method,
            status=status,
            amount=order.total_amount,
            paid_amount=order.total_amount if payment_method == PaymentMethod.PAY_ON_DELIVERY else Decimal("0.00"),
            refunded_amount=Decimal("0.00"),
            currency=settings.RAZORPAY_CURRENCY,
            receipt=f"order_{order.id}",
            checkout_metadata={},
            provider_payload={},
            last_synced_at=get_unix_timestamp(),
        )
        if payment_method == PaymentMethod.PAY_ON_DELIVERY:
            order.status = OrderStatus.CONFIRMED
            order.status_timeline = append_order_timeline(order, OrderStatus.CONFIRMED)
            order.save(update_fields=["status", "status_timeline", "updated_at"])
            send_order_status_email(order)
        return payment_order

    def create_checkout_for_order(self, order) -> dict:
        payment_order = order.payment_order
        if payment_order.payment_method != PaymentMethod.RAZORPAY:
            raise serializers.ValidationError({"detail": "Checkout is only available for Razorpay orders."})
        if payment_order.status in {
            PaymentOrderStatus.CAPTURED,
            PaymentOrderStatus.REFUNDED,
            PaymentOrderStatus.PARTIALLY_REFUNDED,
        }:
            raise serializers.ValidationError({"detail": "This order does not require a new checkout session."})

        if not payment_order.provider_order_id:
            response = self.client.create_razorpay_order(
                amount=payment_order.amount,
                receipt=payment_order.receipt,
                notes={"order_id": str(order.id), "user_id": str(order.user_id)},
            )
            payment_order.provider_order_id = response["id"]
            payment_order.checkout_metadata = {
                "key_id": settings.RAZORPAY_KEY_ID,
                "amount": str(payment_order.amount),
                "currency": payment_order.currency,
            }
            payment_order.provider_payload = response
            payment_order.last_synced_at = get_unix_timestamp()
            payment_order.save(
                update_fields=[
                    "provider_order_id",
                    "checkout_metadata",
                    "provider_payload",
                    "last_synced_at",
                    "updated_at",
                ]
            )

        return {
            "order_id": order.id,
            "payment_order_id": payment_order.id,
            "key_id": settings.RAZORPAY_KEY_ID,
            "razorpay_order_id": payment_order.provider_order_id,
            "amount": payment_order.amount,
            "currency": payment_order.currency,
        }

    def confirm_payment(self, order, razorpay_payment_id: str, razorpay_order_id: str, razorpay_signature: str) -> PaymentOrder:
        payment_order = order.payment_order
        if payment_order.payment_method != PaymentMethod.RAZORPAY:
            raise serializers.ValidationError({"detail": "This order does not use Razorpay."})
        if not payment_order.provider_order_id:
            raise serializers.ValidationError({"detail": "Checkout has not been initialized for this order."})
        if razorpay_order_id != payment_order.provider_order_id:
            raise serializers.ValidationError({"detail": "The submitted Razorpay order does not match this order."})

        transaction_record = payment_order.transactions.filter(provider_payment_id=razorpay_payment_id).first()
        if transaction_record and transaction_record.signature_verified:
            return payment_order

        if not self.client.verify_checkout_signature(payment_order.provider_order_id, razorpay_payment_id, razorpay_signature):
            raise serializers.ValidationError({"detail": "Invalid Razorpay signature."})

        response = self.client.fetch_payment(razorpay_payment_id)
        status_value = self._map_payment_status(response.get("status"))
        captured_amount = amount_from_subunits(response.get("amount_captured") or response.get("amount"))
        defaults = {
            "status": status_value,
            "method": response.get("method", ""),
            "captured_amount": captured_amount,
            "signature_verified": True,
            "error_code": response.get("error_code", "") or "",
            "error_description": response.get("error_description", "") or "",
            "provider_payload": response,
        }
        transaction_record, _ = PaymentTransaction.objects.update_or_create(
            provider_payment_id=razorpay_payment_id,
            payment_order=payment_order,
            defaults=defaults,
        )
        self._apply_payment_state(payment_order, transaction_record)
        return payment_order

    def _apply_payment_state(self, payment_order: PaymentOrder, transaction_record: PaymentTransaction):
        payment_order.last_synced_at = get_unix_timestamp()
        payment_order.provider_payload = transaction_record.provider_payload
        if transaction_record.status == PaymentTransactionStatus.CAPTURED:
            payment_order.status = PaymentOrderStatus.CAPTURED
            payment_order.paid_amount = max(payment_order.paid_amount, transaction_record.captured_amount)
            order = payment_order.order
            if order.status == OrderStatus.PENDING:
                order.status = OrderStatus.CONFIRMED
                order.status_timeline = append_order_timeline(order, OrderStatus.CONFIRMED)
                order.save(update_fields=["status", "status_timeline", "updated_at"])
                send_order_status_email(order)
        elif transaction_record.status == PaymentTransactionStatus.AUTHORIZED:
            payment_order.status = PaymentOrderStatus.AUTHORIZED
        elif transaction_record.status == PaymentTransactionStatus.FAILED:
            payment_order.status = PaymentOrderStatus.FAILED
        payment_order.save(
            update_fields=["status", "paid_amount", "provider_payload", "last_synced_at", "updated_at"]
        )

    @staticmethod
    def _map_payment_status(value: str | None) -> str:
        mapping = {
            "authorized": PaymentTransactionStatus.AUTHORIZED,
            "captured": PaymentTransactionStatus.CAPTURED,
            "failed": PaymentTransactionStatus.FAILED,
        }
        return mapping.get(value or "", PaymentTransactionStatus.CREATED)


class RefundService:
    def __init__(self, client: RazorpayClient | None = None):
        self.client = client or RazorpayClient()

    def refund_order(self, order, reason: str, actor=None) -> RefundTransaction:
        payment_order = getattr(order, "payment_order", None)
        if not payment_order or payment_order.payment_method != PaymentMethod.RAZORPAY:
            raise serializers.ValidationError({"detail": "Refunds are only available for paid Razorpay orders."})
        if payment_order.status not in {
            PaymentOrderStatus.CAPTURED,
            PaymentOrderStatus.PARTIALLY_REFUNDED,
        }:
            raise serializers.ValidationError({"detail": "Only captured Razorpay payments can be refunded."})

        payment_transaction = payment_order.transactions.filter(
            status=PaymentTransactionStatus.CAPTURED,
            signature_verified=True,
        ).order_by("-created_at").first()
        if not payment_transaction:
            raise serializers.ValidationError({"detail": "No captured payment is available for refund."})

        refundable_amount = payment_order.amount - payment_order.refunded_amount
        if refundable_amount <= Decimal("0.00"):
            raise serializers.ValidationError({"detail": "This order has already been fully refunded."})

        response = self.client.create_refund(
            payment_id=payment_transaction.provider_payment_id,
            amount=refundable_amount,
            notes={"reason": reason, "order_id": str(order.id)},
            receipt=f"refund_{order.id}",
        )

        refund = RefundTransaction.objects.create(
            payment_order=payment_order,
            payment_transaction=payment_transaction,
            provider_refund_id=response["id"],
            amount=amount_from_subunits(response.get("amount")),
            status=RefundStatus.PROCESSED if response.get("status") == "processed" else RefundStatus.PENDING,
            reason=reason,
            notes=response.get("notes") or {"reason": reason},
            initiated_by=actor,
            provider_payload=response,
        )
        payment_order.refunded_amount += refund.amount
        refresh_payment_order_status(payment_order)
        return refund


class WebhookService:
    supported_events = {
        "payment.authorized",
        "payment.captured",
        "payment.failed",
        "refund.processed",
        "refund.failed",
    }

    def __init__(self, client: RazorpayClient | None = None):
        self.client = client or RazorpayClient()

    def process_event(self, *, payload: dict, body: bytes, signature: str, event_id: str | None = None) -> PaymentWebhookEvent:
        if not self.client.verify_webhook_signature(body, signature):
            raise serializers.ValidationError({"detail": "Invalid webhook signature."})

        signature_hash = PaymentWebhookEvent.build_signature_hash(body)
        dedupe_key = event_id or signature_hash
        event_type = payload.get("event", "unknown")
        webhook_event, created = PaymentWebhookEvent.objects.get_or_create(
            dedupe_key=dedupe_key,
            defaults={
                "event_type": event_type,
                "signature_hash": signature_hash,
                "payload": payload,
                "processing_result": {},
            },
        )
        if not created and webhook_event.processed:
            return webhook_event

        result = {"event_type": event_type, "status": "ignored"}
        if event_type in self.supported_events:
            result = self._handle_supported_event(event_type, payload)
        webhook_event.event_type = event_type
        webhook_event.signature_hash = signature_hash
        webhook_event.payload = payload
        webhook_event.mark_processed(result=result)
        return webhook_event

    def _handle_supported_event(self, event_type: str, payload: dict) -> dict:
        entity = payload.get("payload", {})
        if event_type.startswith("payment."):
            payment_entity = ((entity.get("payment") or {}).get("entity")) or {}
            provider_order_id = payment_entity.get("order_id")
            payment_id = payment_entity.get("id")
            if not provider_order_id or not payment_id:
                return {"event_type": event_type, "status": "skipped"}

            payment_order = PaymentOrder.objects.filter(provider_order_id=provider_order_id).select_related("order").first()
            if not payment_order:
                return {"event_type": event_type, "status": "missing_payment_order"}

            captured_amount = amount_from_subunits(payment_entity.get("amount_captured") or payment_entity.get("amount"))
            transaction_record, _ = PaymentTransaction.objects.update_or_create(
                provider_payment_id=payment_id,
                payment_order=payment_order,
                defaults={
                    "status": PaymentService._map_payment_status(payment_entity.get("status")),
                    "method": payment_entity.get("method", "") or "",
                    "captured_amount": captured_amount,
                    "signature_verified": True,
                    "error_code": payment_entity.get("error_code", "") or "",
                    "error_description": payment_entity.get("error_description", "") or "",
                    "provider_payload": payment_entity,
                },
            )
            PaymentService(client=self.client)._apply_payment_state(payment_order, transaction_record)
            return {"event_type": event_type, "status": "processed", "payment_order_id": str(payment_order.id)}

        refund_entity = ((entity.get("refund") or {}).get("entity")) or {}
        refund_id = refund_entity.get("id")
        payment_id = refund_entity.get("payment_id")
        if not refund_id or not payment_id:
            return {"event_type": event_type, "status": "skipped"}

        payment_transaction = PaymentTransaction.objects.filter(provider_payment_id=payment_id).select_related("payment_order").first()
        if not payment_transaction:
            return {"event_type": event_type, "status": "missing_payment_transaction"}

        refund, _ = RefundTransaction.objects.update_or_create(
            provider_refund_id=refund_id,
            defaults={
                "payment_order": payment_transaction.payment_order,
                "payment_transaction": payment_transaction,
                "amount": amount_from_subunits(refund_entity.get("amount")),
                "status": RefundStatus.PROCESSED if refund_entity.get("status") == "processed" else RefundStatus.FAILED,
                "reason": (refund_entity.get("notes") or {}).get("reason", "webhook_refund"),
                "notes": refund_entity.get("notes") or {},
                "provider_payload": refund_entity,
            },
        )
        payment_order = payment_transaction.payment_order
        payment_order.refunded_amount = sum(
            payment_order.refunds.filter(status=RefundStatus.PROCESSED).values_list("amount", flat=True),
            Decimal("0.00"),
        )
        refresh_payment_order_status(payment_order)
        return {"event_type": event_type, "status": "processed", "refund_id": str(refund.id)}
