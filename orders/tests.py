from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from orders.models import Order, OrderItem, OrderStatus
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
        self.order = Order.objects.create(user=self.user, status=OrderStatus.PENDING, total_price=Decimal("799.99"))
        OrderItem.objects.create(order=self.order, product=self.product, quantity=1, price=self.product.price)

    def test_user_can_create_order_and_stock_is_deducted(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/orders/",
            {"items": [{"product": str(self.secondary_product.id), "quantity": 2}]},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.secondary_product.refresh_from_db()
        self.assertEqual(self.secondary_product.stock, 13)
        self.assertEqual(response.data["data"]["items"][0]["product"]["name"], "Headphones")

    def test_user_sees_only_own_orders(self):
        Order.objects.create(user=self.other_user, status=OrderStatus.PENDING, total_price=Decimal("199.99"))
        self.client.force_authenticate(self.user)

        response = self.client.get("/orders/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["pagination"]["total_items"], 1)
        self.assertEqual(response.data["data"]["items"][0]["user_id"], str(self.user.id))

    def test_manager_can_view_all_orders(self):
        Order.objects.create(user=self.other_user, status=OrderStatus.PENDING, total_price=Decimal("199.99"))
        self.client.force_authenticate(self.manager)

        response = self.client.get("/orders/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["pagination"]["total_items"], 2)

    def test_order_detail_includes_product_information(self):
        self.client.force_authenticate(self.user)
        response = self.client.get(f"/orders/{self.order.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["items"][0]["product"]["id"], str(self.product.id))
        self.assertEqual(response.data["data"]["items"][0]["product"]["category"]["name"], self.category.name)

    def test_manager_can_update_order_status(self):
        self.client.force_authenticate(self.manager)
        response = self.client.patch(
            f"/orders/{self.order.id}/status/",
            {"status": OrderStatus.CONFIRMED},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["status"], OrderStatus.CONFIRMED)

    def test_user_can_cancel_own_order_and_stock_is_refunded(self):
        self.client.force_authenticate(self.user)
        self.product.stock = 9
        self.product.save(update_fields=["stock", "updated_at"])

        response = self.client.post(f"/orders/{self.order.id}/cancel/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 10)
        self.assertEqual(response.data["data"]["status"], OrderStatus.CANCELLED)

    def test_admin_can_soft_delete_order(self):
        self.client.force_authenticate(self.admin)

        response = self.client.delete(f"/orders/{self.order.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.order.refresh_from_db()
        self.assertTrue(self.order.is_deleted)
        self.assertTrue(OrderItem.all_objects.filter(order=self.order, is_deleted=True).exists())

    def test_invalid_status_transition_returns_error_envelope(self):
        self.order.status = OrderStatus.DELIVERED
        self.order.save(update_fields=["status", "updated_at"])
        self.client.force_authenticate(self.manager)

        response = self.client.patch(
            f"/orders/{self.order.id}/status/",
            {"status": OrderStatus.CANCELLED},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status", response.data["errors"])


class OrderModelTests(APITestCase):
    def test_order_and_order_item_use_uuid_unix_timestamp_and_soft_delete(self):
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
        order = Order.objects.create(user=user, status=OrderStatus.PENDING, total_price=Decimal("99.99"))
        item = OrderItem.objects.create(order=order, product=product, quantity=1, price=product.price)

        order.soft_delete()
        item.soft_delete()

        self.assertIsInstance(order.created_at, int)
        self.assertIsInstance(item.updated_at, int)
        self.assertEqual(Order.objects.filter(id=order.id).count(), 0)
        self.assertEqual(OrderItem.objects.filter(id=item.id).count(), 0)
