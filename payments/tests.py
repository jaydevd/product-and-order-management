import hashlib
import hmac
import json
from decimal import Decimal
from unittest.mock import patch

from django.conf import settings
from rest_framework import status
from rest_framework.test import APITestCase

from orders.models import Order, OrderItem, OrderStatus
from payments.models import (
    PaymentMethod,
    PaymentOrder,
    PaymentOrderStatus,
    PaymentTransaction,
    PaymentTransactionStatus,
    RefundStatus,
    RefundTransaction,
)
from products.models import Product, ProductCategory
from user.models import Role, User


class PaymentApiTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email="admin-payments@example.com",
            password="AdminPass123!",
            role=Role.ADMIN,
            first_name="Admin",
            last_name="User",
        )
        self.user = User.objects.create_user(
            email="user-payments@example.com",
            password="UserPass123!",
            role=Role.USER,
            first_name="Test",
            last_name="User",
        )
        self.other_user = User.objects.create_user(
            email="other-payments@example.com",
            password="OtherPass123!",
            role=Role.USER,
            first_name="Other",
            last_name="User",
        )
        self.category = ProductCategory.objects.create(name="Payments Category", description="Payments")
        self.product = Product.objects.create(
            name="Laptop",
            description="Developer laptop",
            price=Decimal("1000.00"),
            category=self.category,
            stock=5,
            is_available=True,
        )
        self.razorpay_order = Order.objects.create(
            user=self.user,
            status=OrderStatus.PENDING,
            total_amount=Decimal("1000.00"),
            status_timeline=[{"status": OrderStatus.PENDING, "timestamp": 1773662442}],
        )
        OrderItem.objects.create(
            order=self.razorpay_order,
            product=self.product,
            quantity=1,
            price=self.product.price,
            product_name=self.product.name,
            product_description=self.product.description,
            product_unit_price=self.product.price,
            product_category_id=self.category.id,
            product_category_name=self.category.name,
        )
        self.razorpay_payment_order = PaymentOrder.objects.create(
            order=self.razorpay_order,
            provider=PaymentMethod.RAZORPAY,
            payment_method=PaymentMethod.RAZORPAY,
            status=PaymentOrderStatus.PENDING,
            amount=Decimal("1000.00"),
            currency="INR",
            receipt=f"order_{self.razorpay_order.id}",
        )
        self.cod_order = Order.objects.create(
            user=self.user,
            status=OrderStatus.CONFIRMED,
            total_amount=Decimal("1000.00"),
            status_timeline=[
                {"status": OrderStatus.PENDING, "timestamp": 1773662442},
                {"status": OrderStatus.CONFIRMED, "timestamp": 1773662450},
            ],
        )
        OrderItem.objects.create(
            order=self.cod_order,
            product=self.product,
            quantity=1,
            price=self.product.price,
            product_name=self.product.name,
            product_description=self.product.description,
            product_unit_price=self.product.price,
            product_category_id=self.category.id,
            product_category_name=self.category.name,
        )
        self.cod_payment_order = PaymentOrder.objects.create(
            order=self.cod_order,
            provider=PaymentMethod.PAY_ON_DELIVERY,
            payment_method=PaymentMethod.PAY_ON_DELIVERY,
            status=PaymentOrderStatus.PAY_ON_DELIVERY,
            amount=Decimal("1000.00"),
            paid_amount=Decimal("1000.00"),
            currency="INR",
            receipt=f"order_{self.cod_order.id}",
        )

    @patch("payments.services.RazorpayClient.create_razorpay_order")
    def test_checkout_endpoint_creates_checkout_payload(self, mock_create_razorpay_order):
        mock_create_razorpay_order.return_value = {"id": "order_test_123", "status": "created"}
        self.client.force_authenticate(self.user)

        response = self.client.post(f"/payments/orders/{self.razorpay_order.id}/checkout/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["razorpay_order_id"], "order_test_123")
        self.razorpay_payment_order.refresh_from_db()
        self.assertEqual(self.razorpay_payment_order.provider_order_id, "order_test_123")

    def test_checkout_rejects_pay_on_delivery_orders(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(f"/payments/orders/{self.cod_order.id}/checkout/")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("payments.services.RazorpayClient.fetch_payment")
    def test_confirm_endpoint_accepts_valid_signature_and_captures_payment(self, mock_fetch_payment):
        self.razorpay_payment_order.provider_order_id = "order_test_123"
        self.razorpay_payment_order.save(update_fields=["provider_order_id", "updated_at"])
        signature = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode("utf-8"),
            b"order_test_123|pay_test_123",
            hashlib.sha256,
        ).hexdigest()
        mock_fetch_payment.return_value = {
            "id": "pay_test_123",
            "status": "captured",
            "amount": 100000,
            "amount_captured": 100000,
            "method": "card",
        }
        self.client.force_authenticate(self.user)

        response = self.client.post(
            f"/payments/orders/{self.razorpay_order.id}/confirm/",
            {
                "razorpay_payment_id": "pay_test_123",
                "razorpay_order_id": "order_test_123",
                "razorpay_signature": signature,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.razorpay_payment_order.refresh_from_db()
        self.razorpay_order.refresh_from_db()
        self.assertEqual(self.razorpay_payment_order.status, PaymentOrderStatus.CAPTURED)
        self.assertEqual(self.razorpay_order.status, OrderStatus.CONFIRMED)

    def test_confirm_endpoint_rejects_invalid_signature(self):
        self.razorpay_payment_order.provider_order_id = "order_test_123"
        self.razorpay_payment_order.save(update_fields=["provider_order_id", "updated_at"])
        self.client.force_authenticate(self.user)

        response = self.client.post(
            f"/payments/orders/{self.razorpay_order.id}/confirm/",
            {
                "razorpay_payment_id": "pay_test_123",
                "razorpay_order_id": "order_test_123",
                "razorpay_signature": "invalid",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("payments.services.RazorpayClient.fetch_payment")
    def test_duplicate_confirm_calls_are_idempotent(self, mock_fetch_payment):
        self.razorpay_payment_order.provider_order_id = "order_test_123"
        self.razorpay_payment_order.save(update_fields=["provider_order_id", "updated_at"])
        signature = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode("utf-8"),
            b"order_test_123|pay_test_123",
            hashlib.sha256,
        ).hexdigest()
        mock_fetch_payment.return_value = {
            "id": "pay_test_123",
            "status": "captured",
            "amount": 100000,
            "amount_captured": 100000,
            "method": "card",
        }
        self.client.force_authenticate(self.user)

        payload = {
            "razorpay_payment_id": "pay_test_123",
            "razorpay_order_id": "order_test_123",
            "razorpay_signature": signature,
        }
        first = self.client.post(f"/payments/orders/{self.razorpay_order.id}/confirm/", payload, format="json")
        second = self.client.post(f"/payments/orders/{self.razorpay_order.id}/confirm/", payload, format="json")

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertEqual(PaymentTransaction.objects.filter(provider_payment_id="pay_test_123").count(), 1)

    def test_users_cannot_access_other_users_payment_endpoints(self):
        self.client.force_authenticate(self.other_user)

        response = self.client.get(f"/payments/orders/{self.razorpay_order.id}/")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_unpaid_razorpay_order_cannot_be_confirmed_from_order_status_endpoint(self):
        manager = User.objects.create_user(
            email="manager-payments@example.com",
            password="ManagerPass123!",
            role=Role.MANAGER,
            first_name="Manager",
            last_name="User",
        )
        self.client.force_authenticate(manager)

        response = self.client.patch(
            f"/orders/{self.razorpay_order.id}/status/",
            {"status": OrderStatus.CONFIRMED},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("payments.services.RazorpayClient.create_refund")
    def test_paid_razorpay_order_cancellation_creates_refund(self, mock_create_refund):
        self.razorpay_payment_order.status = PaymentOrderStatus.CAPTURED
        self.razorpay_payment_order.paid_amount = Decimal("1000.00")
        self.razorpay_payment_order.save(update_fields=["status", "paid_amount", "updated_at"])
        PaymentTransaction.objects.create(
            payment_order=self.razorpay_payment_order,
            provider_payment_id="pay_test_123",
            status=PaymentTransactionStatus.CAPTURED,
            method="card",
            captured_amount=Decimal("1000.00"),
            signature_verified=True,
            provider_payload={"id": "pay_test_123"},
        )
        self.product.stock = 4
        self.product.save(update_fields=["stock", "updated_at"])
        mock_create_refund.return_value = {
            "id": "rfnd_test_123",
            "amount": 100000,
            "status": "processed",
            "notes": {"reason": "order_cancelled"},
        }
        self.client.force_authenticate(self.user)

        response = self.client.post(f"/orders/{self.razorpay_order.id}/cancel/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(RefundTransaction.objects.filter(provider_refund_id="rfnd_test_123").exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)

    def test_pay_on_delivery_cancellation_restores_stock_without_refund(self):
        self.product.stock = 4
        self.product.save(update_fields=["stock", "updated_at"])
        self.client.force_authenticate(self.user)

        response = self.client.post(f"/orders/{self.cod_order.id}/cancel/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(RefundTransaction.objects.exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)

    @patch("payments.services.RazorpayClient.create_refund")
    def test_manual_admin_refund_works_for_paid_razorpay_orders(self, mock_create_refund):
        self.razorpay_payment_order.status = PaymentOrderStatus.CAPTURED
        self.razorpay_payment_order.paid_amount = Decimal("1000.00")
        self.razorpay_payment_order.save(update_fields=["status", "paid_amount", "updated_at"])
        PaymentTransaction.objects.create(
            payment_order=self.razorpay_payment_order,
            provider_payment_id="pay_test_123",
            status=PaymentTransactionStatus.CAPTURED,
            method="card",
            captured_amount=Decimal("1000.00"),
            signature_verified=True,
            provider_payload={"id": "pay_test_123"},
        )
        mock_create_refund.return_value = {
            "id": "rfnd_test_456",
            "amount": 100000,
            "status": "processed",
            "notes": {"reason": "miscellaneous"},
        }
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            f"/payments/orders/{self.razorpay_order.id}/refund/",
            {"reason": "miscellaneous"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(RefundTransaction.objects.get(provider_refund_id="rfnd_test_456").status, RefundStatus.PROCESSED)

    def test_manual_admin_refund_is_forbidden_for_pay_on_delivery_orders(self):
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            f"/payments/orders/{self.cod_order.id}/refund/",
            {"reason": "miscellaneous"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_webhook_processing_is_idempotent(self):
        self.razorpay_payment_order.provider_order_id = "order_test_123"
        self.razorpay_payment_order.save(update_fields=["provider_order_id", "updated_at"])
        body = json.dumps(
            {
                "event": "payment.captured",
                "payload": {
                    "payment": {
                        "entity": {
                            "id": "pay_test_123",
                            "order_id": "order_test_123",
                            "status": "captured",
                            "amount": 100000,
                            "amount_captured": 100000,
                            "method": "upi",
                        }
                    }
                },
            }
        ).encode("utf-8")
        signature = hmac.new(settings.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"), body, hashlib.sha256).hexdigest()

        first = self.client.post(
            "/payments/webhooks/razorpay/",
            data=body,
            content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE=signature,
            HTTP_X_RAZORPAY_EVENT_ID="evt_123",
        )
        second = self.client.post(
            "/payments/webhooks/razorpay/",
            data=body,
            content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE=signature,
            HTTP_X_RAZORPAY_EVENT_ID="evt_123",
        )

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertEqual(PaymentTransaction.objects.filter(provider_payment_id="pay_test_123").count(), 1)
        self.razorpay_payment_order.refresh_from_db()
        self.assertEqual(self.razorpay_payment_order.status, PaymentOrderStatus.CAPTURED)
