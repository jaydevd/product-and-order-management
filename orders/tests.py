from decimal import Decimal
from unittest.mock import patch

from django.core import mail
from rest_framework import status
from rest_framework.test import APIRequestFactory, APITestCase

from orders.models import Order, OrderItem, OrderStatus
from orders.serializers import OrderCreateSerializer, OrderStatusUpdateSerializer
from payments.models import PaymentMethod, PaymentOrder, PaymentOrderStatus
from products.models import Product, ProductCategory
from user.models import Role, User


class OrderApiTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(email="admin@example.com", password="AdminPass123!", role=Role.ADMIN)
        self.manager = User.objects.create_user(
            email="manager@example.com",
            password="ManagerPass123!",
            role=Role.MANAGER,
        )
        self.user = User.objects.create_user(email="user@example.com", password="UserPass123!", role=Role.USER)
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="OtherPass123!",
            role=Role.USER,
        )
        self.category = ProductCategory.objects.create(name="Electronics", description="Devices")
        self.product = Product.objects.create(
            name="Phone",
            description="Smartphone",
            price=Decimal("799.99"),
            category=self.category,
            stock=10,
            is_available=True,
        )
        self.secondary_product = Product.objects.create(
            name="Headphones",
            description="Wireless headset",
            price=Decimal("199.99"),
            category=self.category,
            stock=15,
            is_available=True,
        )
        self.order = Order.objects.create(
            user=self.user,
            status=OrderStatus.PENDING,
            total_amount=Decimal("799.99"),
            status_timeline=[{"status": OrderStatus.PENDING, "timestamp": 1773662442}],
        )
        OrderItem.objects.create(
            order=self.order,
            product=self.product,
            quantity=1,
            price=Decimal("799.99"),
            product_name=self.product.name,
            product_description=self.product.description,
            product_unit_price=self.product.price,
            product_category_id=self.category.id,
            product_category_name=self.category.name,
            created_at=1773662442,
            updated_at=1773662442,
        )

    def test_user_can_create_order_and_stock_is_deducted(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/orders/",
            {
                "items": [{"product": str(self.secondary_product.id), "quantity": 2}],
                "payment_method": PaymentMethod.RAZORPAY,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.secondary_product.refresh_from_db()
        self.assertEqual(self.secondary_product.stock, 13)
        self.assertEqual(response.data["data"]["items"][0]["product"]["name"], "Headphones")
        self.assertIn("timeline", response.data["data"])
        self.assertEqual(response.data["data"]["payment"]["payment_method"], PaymentMethod.RAZORPAY)

    def test_user_can_create_pay_on_delivery_order_and_it_is_confirmed(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/orders/",
            {
                "items": [{"product": str(self.secondary_product.id), "quantity": 1}],
                "payment_method": PaymentMethod.PAY_ON_DELIVERY,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["data"]["status"], OrderStatus.CONFIRMED)
        self.assertEqual(response.data["data"]["payment"]["payment_method"], PaymentMethod.PAY_ON_DELIVERY)
        self.assertEqual(response.data["data"]["payment"]["status"], PaymentOrderStatus.PAY_ON_DELIVERY)
        self.assertEqual(response.data["data"]["timeline"][-1]["status"], OrderStatus.CONFIRMED)

    def test_user_sees_only_own_orders_and_list_excludes_status_display(self):
        Order.objects.create(
            user=self.other_user,
            status=OrderStatus.PENDING,
            total_amount=Decimal("199.99"),
            status_timeline=[{"status": OrderStatus.PENDING, "timestamp": 1773662442}],
        )
        self.client.force_authenticate(self.user)

        response = self.client.get("/orders/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["pagination"]["total_items"], 1)
        self.assertEqual(response.data["data"]["items"][0]["user_id"], str(self.user.id))
        self.assertNotIn("status_display", response.data["data"]["items"][0])
        self.assertEqual(response.data["data"]["items"][0]["item_count"], 1)

    def test_manager_can_view_all_orders(self):
        Order.objects.create(
            user=self.other_user,
            status=OrderStatus.PENDING,
            total_amount=Decimal("199.99"),
            status_timeline=[{"status": OrderStatus.PENDING, "timestamp": 1773662442}],
        )
        self.client.force_authenticate(self.manager)

        response = self.client.get("/orders/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["pagination"]["total_items"], 2)

    def test_order_list_searches_by_product_snapshot_name(self):
        self.client.force_authenticate(self.manager)

        response = self.client.get("/orders/?search=Phone")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["pagination"]["total_items"], 1)
        self.assertEqual(response.data["data"]["items"][0]["id"], str(self.order.id))

    def test_order_list_searches_by_product_category_snapshot_name(self):
        self.client.force_authenticate(self.manager)

        response = self.client.get("/orders/?search=Electronics")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["pagination"]["total_items"], 1)
        self.assertEqual(response.data["data"]["items"][0]["id"], str(self.order.id))

    def test_order_list_searches_by_exact_order_id(self):
        self.client.force_authenticate(self.manager)

        response = self.client.get(f"/orders/?search={self.order.id}")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["pagination"]["total_items"], 1)
        self.assertEqual(response.data["data"]["items"][0]["id"], str(self.order.id))

    def test_order_list_search_does_not_duplicate_order_when_multiple_items_match(self):
        OrderItem.objects.create(
            order=self.order,
            product=self.secondary_product,
            quantity=1,
            price=Decimal("199.99"),
            product_name="Phone Case",
            product_description="Phone accessory",
            product_unit_price=Decimal("199.99"),
            product_category_id=self.category.id,
            product_category_name=self.category.name,
            created_at=1773662443,
            updated_at=1773662443,
        )
        self.client.force_authenticate(self.manager)

        response = self.client.get("/orders/?search=Phone")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["pagination"]["total_items"], 1)
        self.assertEqual(len(response.data["data"]["items"]), 1)

    def test_order_list_supports_ordering_by_total_amount(self):
        higher_total_order = Order.objects.create(
            user=self.other_user,
            status=OrderStatus.PENDING,
            total_amount=Decimal("999.99"),
            status_timeline=[{"status": OrderStatus.PENDING, "timestamp": 1773662444}],
        )
        self.client.force_authenticate(self.manager)

        response = self.client.get("/orders/?ordering=total_amount")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["items"][0]["id"], str(self.order.id))
        self.assertEqual(response.data["data"]["items"][1]["id"], str(higher_total_order.id))

    def test_order_list_supports_ordering_by_status(self):
        self.order.status = OrderStatus.SHIPPED
        self.order.save(update_fields=["status", "updated_at"])
        other_order = Order.objects.create(
            user=self.other_user,
            status=OrderStatus.PENDING,
            total_amount=Decimal("199.99"),
            status_timeline=[{"status": OrderStatus.PENDING, "timestamp": 1773662445}],
        )
        self.client.force_authenticate(self.manager)

        response = self.client.get("/orders/?ordering=status")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["items"][0]["id"], str(other_order.id))
        self.assertEqual(response.data["data"]["items"][1]["id"], str(self.order.id))

    def test_order_detail_uses_snapshot_information_after_product_change(self):
        self.product.name = "Phone Updated"
        self.product.description = "Updated description"
        self.product.save(update_fields=["name", "description", "updated_at"])

        self.client.force_authenticate(self.user)
        response = self.client.get(f"/orders/{self.order.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["items"][0]["product"]["name"], "Phone")
        self.assertEqual(response.data["data"]["items"][0]["product"]["category"]["name"], self.category.name)

    def test_order_detail_survives_product_soft_delete(self):
        self.product.soft_delete()

        self.client.force_authenticate(self.user)
        response = self.client.get(f"/orders/{self.order.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["items"][0]["product"]["name"], "Phone")
        self.assertEqual(response.data["data"]["items"][0]["product"]["id"], str(self.product.id))

    def test_delivered_timeline_hidden_for_user_but_visible_for_manager(self):
        self.order.status = OrderStatus.DELIVERED
        self.order.status_timeline = [
            {"status": OrderStatus.PENDING, "timestamp": 1773662442},
            {"status": OrderStatus.CONFIRMED, "timestamp": 1773662450},
            {"status": OrderStatus.SHIPPED, "timestamp": 1773662460},
            {"status": OrderStatus.DELIVERED, "timestamp": 1773662470},
        ]
        self.order.save(update_fields=["status", "status_timeline", "updated_at"])

        self.client.force_authenticate(self.user)
        user_response = self.client.get(f"/orders/{self.order.id}/")
        self.assertEqual(user_response.data["data"]["timeline"], [])

        self.client.force_authenticate(self.manager)
        manager_response = self.client.get(f"/orders/{self.order.id}/")
        self.assertEqual(len(manager_response.data["data"]["timeline"]), 4)

    def test_manager_can_update_order_status(self):
        self.client.force_authenticate(self.manager)
        response = self.client.patch(
            f"/orders/{self.order.id}/status/",
            {"status": OrderStatus.CONFIRMED},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["data"]["status"], OrderStatus.CONFIRMED)
        self.assertEqual(response.data["data"]["timeline"][-1]["status"], OrderStatus.CONFIRMED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Your order has been confirmed", mail.outbox[0].subject)
        self.assertEqual(len(mail.outbox[0].alternatives), 1)
        self.assertIn("Order confirmed", mail.outbox[0].alternatives[0][0])
        self.assertIn("Phone", mail.outbox[0].alternatives[0][0])
        self.assertIn("799.99", mail.outbox[0].alternatives[0][0])

    def test_manager_can_mark_order_delivered_and_send_email(self):
        self.order.status = OrderStatus.SHIPPED
        self.order.status_timeline = [
            {"status": OrderStatus.PENDING, "timestamp": 1773662442},
            {"status": OrderStatus.CONFIRMED, "timestamp": 1773662450},
            {"status": OrderStatus.SHIPPED, "timestamp": 1773662460},
        ]
        self.order.save(update_fields=["status", "status_timeline", "updated_at"])
        self.client.force_authenticate(self.manager)

        response = self.client.patch(
            f"/orders/{self.order.id}/status/",
            {"status": OrderStatus.DELIVERED},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["data"]["status"], OrderStatus.DELIVERED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Your order has been delivered", mail.outbox[0].subject)
        html_body = mail.outbox[0].alternatives[0][0]
        self.assertIn("Order delivered", html_body)
        self.assertIn("March", html_body)
        self.assertIn("Delivered", html_body)

    def test_status_update_logs_and_returns_global_500_when_email_fails(self):
        self.client.force_authenticate(self.manager)

        with patch("orders.serializers.send_order_status_email", side_effect=RuntimeError("Mail transport failed")):
            with self.assertLogs("orders", level="ERROR") as captured_logs:
                response = self.client.patch(
                    f"/orders/{self.order.id}/status/",
                    {"status": OrderStatus.CONFIRMED},
                    format="json",
                )

        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertEqual(response.data["message"], "An unexpected error occurred.")
        self.assertEqual(response.data["errors"]["detail"], "Internal server error.")
        self.assertTrue(any("Order status update failed." in message for message in captured_logs.output))

    def test_manager_cannot_cancel_pending_order_from_status_endpoint(self):
        self.client.force_authenticate(self.manager)

        response = self.client.patch(
            f"/orders/{self.order.id}/status/",
            {"status": OrderStatus.CANCELLED},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status", response.data["errors"])
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PENDING)

    def test_manager_cannot_cancel_confirmed_order_from_status_endpoint(self):
        self.order.status = OrderStatus.CONFIRMED
        self.order.save(update_fields=["status", "updated_at"])
        self.client.force_authenticate(self.manager)

        response = self.client.patch(
            f"/orders/{self.order.id}/status/",
            {"status": OrderStatus.CANCELLED},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status", response.data["errors"])
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.CONFIRMED)

    def test_user_can_cancel_own_order_and_stock_is_refunded(self):
        self.client.force_authenticate(self.user)
        self.product.stock = 9
        self.product.save(update_fields=["stock", "updated_at"])

        response = self.client.post(f"/orders/{self.order.id}/cancel/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 10)
        self.assertEqual(response.data["data"]["status"], OrderStatus.CANCELLED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Your order has been cancelled", mail.outbox[0].subject)
        html_body = mail.outbox[0].alternatives[0][0]
        self.assertIn("Order cancelled", html_body)
        self.assertIn("Cancelled", html_body)
        self.assertIn("Phone", html_body)

    def test_cancel_logs_and_returns_global_500_when_email_fails(self):
        self.client.force_authenticate(self.user)
        self.product.stock = 9
        self.product.save(update_fields=["stock", "updated_at"])

        with patch("orders.views.send_order_status_email", side_effect=RuntimeError("Mail transport failed")):
            with self.assertLogs("orders", level="ERROR") as captured_logs:
                response = self.client.post(f"/orders/{self.order.id}/cancel/")

        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertEqual(response.data["message"], "An unexpected error occurred.")
        self.assertEqual(response.data["errors"]["detail"], "Internal server error.")
        self.assertTrue(any("Order cancellation failed." in message for message in captured_logs.output))

    def test_admin_can_soft_delete_order_and_items(self):
        self.client.force_authenticate(self.admin)

        response = self.client.delete(f"/orders/{self.order.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.order.refresh_from_db()
        self.assertTrue(self.order.is_deleted)
        self.assertTrue(OrderItem.all_objects.filter(order=self.order, is_deleted=True).exists())

    def test_cancelled_status_is_rejected_from_status_endpoint(self):
        self.order.status = OrderStatus.SHIPPED
        self.order.save(update_fields=["status", "updated_at"])
        self.client.force_authenticate(self.manager)

        response = self.client.patch(
            f"/orders/{self.order.id}/status/",
            {"status": OrderStatus.CANCELLED},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status", response.data["errors"])
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.SHIPPED)


class OrderModelTests(APITestCase):
    def test_order_and_order_item_use_unix_timestamp_soft_delete_and_snapshots(self):
        user = User.objects.create_user(email="model@example.com", password="ModelPass123!", role=Role.USER)
        category = ProductCategory.objects.create(name="Model Category", description="Model")
        product = Product.objects.create(
            name="Model Product",
            description="Model Product",
            price=Decimal("99.99"),
            category=category,
            stock=3,
            is_available=True,
        )
        order = Order.objects.create(
            user=user,
            status=OrderStatus.PENDING,
            total_amount=Decimal("99.99"),
            status_timeline=[{"status": OrderStatus.PENDING, "timestamp": 1773662442}],
        )
        item = OrderItem.objects.create(
            order=order,
            product=product,
            quantity=1,
            price=product.price,
            product_name=product.name,
            product_description=product.description,
            product_unit_price=product.price,
            product_category_id=category.id,
            product_category_name=category.name,
        )

        order.soft_delete()
        item.soft_delete()

        self.assertIsInstance(order.created_at, int)
        self.assertIsInstance(item.updated_at, int)
        self.assertEqual(Order.objects.filter(id=order.id).count(), 0)
        self.assertEqual(OrderItem.objects.filter(id=item.id).count(), 0)
        self.assertEqual(item.product_name, "Model Product")


class OrderSerializerTests(APITestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create_user(email="serializer@example.com", password="SerializerPass123!", role=Role.USER)
        self.category = ProductCategory.objects.create(name="Serializer Category", description="Serializer")
        self.product = Product.objects.create(
            name="Serializer Product",
            description="Serializer Product",
            price=Decimal("49.99"),
            category=self.category,
            stock=5,
            is_available=True,
        )

    def test_order_create_serializer_raises_unexpected_persistence_errors(self):
        request = self.factory.post("/orders/", {}, format="json")
        request.user = self.user
        serializer = OrderCreateSerializer(
            data={"items": [{"product": str(self.product.id), "quantity": 1}], "payment_method": PaymentMethod.RAZORPAY},
            context={"request": request},
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

        with patch("orders.serializers.OrderItem.objects.create", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                serializer.save()

    def test_pending_razorpay_order_cannot_be_confirmed_until_payment_is_captured(self):
        order = Order.objects.create(
            user=self.user,
            status=OrderStatus.PENDING,
            total_amount=Decimal("49.99"),
            status_timeline=[{"status": OrderStatus.PENDING, "timestamp": 1773662442}],
        )
        PaymentOrder.objects.create(
            order=order,
            provider=PaymentMethod.RAZORPAY,
            payment_method=PaymentMethod.RAZORPAY,
            status=PaymentOrderStatus.PENDING,
            amount=Decimal("49.99"),
            currency="INR",
            receipt=f"order_{order.id}",
        )
        serializer = OrderStatusUpdateSerializer(instance=order, data={"status": OrderStatus.CONFIRMED}, partial=True)
        self.assertFalse(serializer.is_valid())
        self.assertIn("status", serializer.errors)
