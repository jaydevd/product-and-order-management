import json

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.views import APIView

from common.responses import error_response, success_response
from common.views import ResponseEnvelopeMixin
from orders.models import Order
from payments.serializers import (
    PaymentCheckoutSerializer,
    PaymentConfirmSerializer,
    PaymentDetailSerializer,
    RefundCreateSerializer,
)
from payments.services import PaymentService, RefundService, WebhookService
from user.models import Role


class PaymentAccessMixin:
    def get_order(self, order_id, user):
        order = get_object_or_404(Order.objects.select_related("payment_order", "user"), id=order_id)
        if user.role in {Role.ADMIN, Role.MANAGER} or order.user_id == user.id:
            return order
        return None


class PaymentOrderDetailView(ResponseEnvelopeMixin, PaymentAccessMixin, APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: PaymentDetailSerializer})
    def get(self, request, order_id):
        order = self.get_order(order_id, request.user)
        if order is None:
            return error_response("You do not have permission to perform this action.", status_code=status.HTTP_403_FORBIDDEN)
        payment_order = order.payment_order
        data = {
            "order_id": order.id,
            "payment": payment_order,
            "transactions": payment_order.transactions.filter(is_deleted=False),
            "refunds": payment_order.refunds.filter(is_deleted=False),
        }
        serializer = PaymentDetailSerializer(data)
        return self.success(data=serializer.data, message="Payment details retrieved successfully.")


class PaymentCheckoutView(PaymentAccessMixin, APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=None, responses={200: PaymentCheckoutSerializer})
    def post(self, request, order_id):
        order = self.get_order(order_id, request.user)
        if order is None or order.user_id != request.user.id:
            return error_response("You do not have permission to perform this action.", status_code=status.HTTP_403_FORBIDDEN)
        payload = PaymentService().create_checkout_for_order(order)
        serializer = PaymentCheckoutSerializer(payload)
        return success_response("Checkout session created successfully.", data=serializer.data)


class PaymentConfirmView(PaymentAccessMixin, APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=PaymentConfirmSerializer, responses={200: PaymentDetailSerializer})
    def post(self, request, order_id):
        order = self.get_order(order_id, request.user)
        if order is None or order.user_id != request.user.id:
            return error_response("You do not have permission to perform this action.", status_code=status.HTTP_403_FORBIDDEN)
        serializer = PaymentConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payment_order = PaymentService().confirm_payment(order, **serializer.validated_data)
        output = PaymentDetailSerializer(
            {
                "order_id": order.id,
                "payment": payment_order,
                "transactions": payment_order.transactions.filter(is_deleted=False),
                "refunds": payment_order.refunds.filter(is_deleted=False),
            }
        ).data
        return success_response("Payment confirmed successfully.", data=output)


class PaymentRefundView(PaymentAccessMixin, APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=RefundCreateSerializer, responses={200: PaymentDetailSerializer})
    def post(self, request, order_id):
        if request.user.role != Role.ADMIN:
            return error_response("You do not have permission to perform this action.", status_code=status.HTTP_403_FORBIDDEN)
        order = self.get_order(order_id, request.user)
        serializer = RefundCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        RefundService().refund_order(order, serializer.validated_data["reason"], actor=request.user)
        payment_order = order.payment_order
        output = PaymentDetailSerializer(
            {
                "order_id": order.id,
                "payment": payment_order,
                "transactions": payment_order.transactions.filter(is_deleted=False),
                "refunds": payment_order.refunds.filter(is_deleted=False),
            }
        ).data
        return success_response("Refund initiated successfully.", data=output)


class RazorpayWebhookView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def post(self, request):
        signature = request.headers.get("X-Razorpay-Signature", "")
        event_id = request.headers.get("X-Razorpay-Event-Id")
        body = request.body
        payload = json.loads(body.decode("utf-8") or "{}")
        WebhookService().process_event(payload=payload, body=body, signature=signature, event_id=event_id)
        return success_response("Webhook processed successfully.", data=None)
