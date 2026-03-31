import hashlib
import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from common.models import TimeStampedSoftDeleteModel, get_unix_timestamp


class PaymentMethod(models.TextChoices):
    RAZORPAY = "razorpay", "Razorpay"
    PAY_ON_DELIVERY = "pay_on_delivery", "Pay On Delivery"


class PaymentProvider(models.TextChoices):
    RAZORPAY = "razorpay", "Razorpay"
    PAY_ON_DELIVERY = "pay_on_delivery", "Pay On Delivery"


class PaymentOrderStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    AUTHORIZED = "authorized", "Authorized"
    CAPTURED = "captured", "Captured"
    FAILED = "failed", "Failed"
    REFUNDED = "refunded", "Refunded"
    PARTIALLY_REFUNDED = "partially_refunded", "Partially Refunded"
    PAY_ON_DELIVERY = "pay_on_delivery", "Pay On Delivery"
    CANCELLED = "cancelled", "Cancelled"


class PaymentTransactionStatus(models.TextChoices):
    CREATED = "created", "Created"
    AUTHORIZED = "authorized", "Authorized"
    CAPTURED = "captured", "Captured"
    FAILED = "failed", "Failed"


class RefundStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    PROCESSED = "processed", "Processed"
    FAILED = "failed", "Failed"


class PaymentOrder(TimeStampedSoftDeleteModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.OneToOneField(
        "orders.Order",
        on_delete=models.CASCADE,
        related_name="payment_order",
    )
    provider = models.CharField(max_length=32, choices=PaymentProvider.choices)
    payment_method = models.CharField(max_length=32, choices=PaymentMethod.choices)
    status = models.CharField(
        max_length=32,
        choices=PaymentOrderStatus.choices,
        default=PaymentOrderStatus.PENDING,
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    paid_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    refunded_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=8, default="INR")
    receipt = models.CharField(max_length=255)
    provider_order_id = models.CharField(max_length=255, blank=True, null=True, db_index=True)
    checkout_metadata = models.JSONField(default=dict, blank=True)
    provider_payload = models.JSONField(default=dict, blank=True)
    last_synced_at = models.BigIntegerField(blank=True, null=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"PaymentOrder {self.id} for order {self.order_id}"

    @property
    def checkout_required(self) -> bool:
        return self.payment_method == PaymentMethod.RAZORPAY and self.status not in {
            PaymentOrderStatus.CAPTURED,
            PaymentOrderStatus.REFUNDED,
            PaymentOrderStatus.PARTIALLY_REFUNDED,
        }


class PaymentTransaction(TimeStampedSoftDeleteModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payment_order = models.ForeignKey(
        PaymentOrder,
        on_delete=models.CASCADE,
        related_name="transactions",
    )
    provider_payment_id = models.CharField(max_length=255, unique=True)
    status = models.CharField(max_length=32, choices=PaymentTransactionStatus.choices)
    method = models.CharField(max_length=64, blank=True)
    captured_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    signature_verified = models.BooleanField(default=False)
    error_code = models.CharField(max_length=255, blank=True)
    error_description = models.TextField(blank=True)
    provider_payload = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.provider_payment_id


class RefundTransaction(TimeStampedSoftDeleteModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payment_order = models.ForeignKey(
        PaymentOrder,
        on_delete=models.CASCADE,
        related_name="refunds",
    )
    payment_transaction = models.ForeignKey(
        PaymentTransaction,
        on_delete=models.SET_NULL,
        related_name="refunds",
        null=True,
        blank=True,
    )
    provider_refund_id = models.CharField(max_length=255, unique=True)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    status = models.CharField(max_length=32, choices=RefundStatus.choices)
    reason = models.CharField(max_length=255)
    notes = models.JSONField(default=dict, blank=True)
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="initiated_refunds",
        null=True,
        blank=True,
    )
    provider_payload = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.provider_refund_id


class PaymentWebhookEvent(TimeStampedSoftDeleteModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dedupe_key = models.CharField(max_length=255, unique=True)
    event_type = models.CharField(max_length=255)
    signature_hash = models.CharField(max_length=64)
    processed = models.BooleanField(default=False)
    payload = models.JSONField(default=dict, blank=True)
    processing_result = models.JSONField(default=dict, blank=True)
    processed_at = models.BigIntegerField(blank=True, null=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.dedupe_key

    @classmethod
    def build_signature_hash(cls, payload_bytes: bytes) -> str:
        return hashlib.sha256(payload_bytes).hexdigest()

    def mark_processed(self, result: dict | None = None):
        self.processed = True
        self.processing_result = result or {}
        self.processed_at = get_unix_timestamp()
        self.save(update_fields=["processed", "processing_result", "processed_at", "updated_at"])
