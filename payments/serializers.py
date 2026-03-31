from rest_framework import serializers

from payments.models import (
    PaymentMethod,
    PaymentOrder,
    PaymentOrderStatus,
    PaymentTransaction,
    RefundTransaction,
)


class PaymentSummarySerializer(serializers.ModelSerializer):
    checkout_required = serializers.BooleanField(read_only=True)

    class Meta:
        model = PaymentOrder
        fields = (
            "provider",
            "payment_method",
            "status",
            "amount",
            "paid_amount",
            "refunded_amount",
            "currency",
            "receipt",
            "provider_order_id",
            "checkout_required",
        )
        read_only_fields = fields


class PaymentTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentTransaction
        fields = (
            "provider_payment_id",
            "status",
            "method",
            "captured_amount",
            "signature_verified",
            "error_code",
            "error_description",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class RefundTransactionSerializer(serializers.ModelSerializer):
    initiated_by = serializers.SerializerMethodField()

    class Meta:
        model = RefundTransaction
        fields = (
            "provider_refund_id",
            "amount",
            "status",
            "reason",
            "notes",
            "initiated_by",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_initiated_by(self, obj):
        if not obj.initiated_by_id:
            return None
        return str(obj.initiated_by_id)


class PaymentDetailSerializer(serializers.Serializer):
    order_id = serializers.UUIDField(format="hex_verbose")
    payment = PaymentSummarySerializer()
    transactions = PaymentTransactionSerializer(many=True)
    refunds = RefundTransactionSerializer(many=True)


class PaymentCheckoutSerializer(serializers.Serializer):
    order_id = serializers.UUIDField(format="hex_verbose")
    payment_order_id = serializers.UUIDField(format="hex_verbose")
    key_id = serializers.CharField()
    razorpay_order_id = serializers.CharField()
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    currency = serializers.CharField()


class PaymentConfirmSerializer(serializers.Serializer):
    razorpay_payment_id = serializers.CharField()
    razorpay_order_id = serializers.CharField()
    razorpay_signature = serializers.CharField()


class RefundCreateSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255)


class OrderPaymentMethodSerializer(serializers.Serializer):
    payment_method = serializers.ChoiceField(choices=PaymentMethod.choices)


class PaymentStateValidator:
    @staticmethod
    def ensure_checkout_supported(payment_order: PaymentOrder):
        if payment_order.payment_method != PaymentMethod.RAZORPAY:
            raise serializers.ValidationError({"detail": "Checkout is only available for Razorpay orders."})
        if payment_order.status in {
            PaymentOrderStatus.CAPTURED,
            PaymentOrderStatus.REFUNDED,
            PaymentOrderStatus.PARTIALLY_REFUNDED,
        }:
            raise serializers.ValidationError({"detail": "This order does not require a new checkout session."})
