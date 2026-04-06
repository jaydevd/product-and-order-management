from decimal import Decimal
from unittest.mock import patch

from django.core import mail
from rest_framework import status
from rest_framework.test import APIRequestFactory, APITestCase

from orders.models import Order, OrderItem, OrderStatus
from orders.serializers import OrderCreateSerializer
from products.models import Product, ProductCategory
from user.models import CityMaster, PincodeMaster, Role, StateMaster, User, UserAddress


class OrderApiTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(email="admin@example.com", password="AdminPass123!", role=Role.ADMIN)
        self.manager = User.objects.create_user(
            email="manager@example.com",
            password="ManagerPass123!",
            role=Role.MANAGER,
        )
        self.user = User.objects.create_user(
            email="user@example.com",
            password="UserPass123!",
            role=Role.USER,
            primary_phone_number="9876543210",
            alternate_phone_number="9123456780",
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="OtherPass123!",
            role=Role.USER,
            primary_phone_number="9988776655",
        )
        self.state = StateMaster.objects.create(code="MH", name="Maharashtra")
        self.city = CityMaster.objects.create(state=self.state, name="Mumbai")
        self.pincode = PincodeMaster.objects.create(city=self.city, code="400001")
        self.address = UserAddress.objects.create(
            user=self.user,
            label="home",
            block_number="12A",
            house_name="Sea View",
            street_area="Marine Drive",
            state=self.state,
            city=self.city,
            pincode=self.pincode,
        )
        self.other_address = UserAddress.objects.create(
            user=self.other_user,
            label="home",
            block_number="7",
            house_name="Other Home",
            street_area="Link Road",
            state=self.state,
            city=self.city,
            pincode=self.pincode,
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
            contact_phone_number="9876543210",
            delivery_address={
                "label": "home",
                "recipient_name": "",
                "block_number": "12A",
                "house_name": "Sea View",
                "street_area": "Marine Drive",
                "landmark": "",
                "state": {"id": str(self.state.id), "code": "MH", "name": "Maharashtra"},
                "city": {"id": str(self.city.id), "name": "Mumbai", "state": {"id": str(self.state.id), "code": "MH", "name": "Maharashtra"}},
                "pincode": {"id": str(self.pincode.id), "code": "400001"},
                "country_code": "+91",
            },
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
                "phone_type": "primary",
                "address_id": str(self.address.id),
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.secondary_product.refresh_from_db()
        self.assertEqual(self.secondary_product.stock, 13)
        self.assertEqual(response.data["data"]["items"][0]["product"]["name"], "Headphones")
        self.assertIn("timeline", response.data["data"])
        self.assertEqual(response.data["data"]["contact_phone_number"], "9876543210")
        self.assertEqual(response.data["data"]["delivery_address"]["country_code"], "+91")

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
        self.assertEqual(response.data["data"]["contact_phone_number"], "9876543210")
        self.assertEqual(response.data["data"]["delivery_address"]["pincode"]["code"], "400001")

    def test_order_detail_survives_product_soft_delete(self):
        self.product.soft_delete()

        self.client.force_authenticate(self.user)
        response = self.client.get(f"/orders/{self.order.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["items"][0]["product"]["name"], "Phone")
        self.assertEqual(response.data["data"]["items"][0]["product"]["id"], str(self.product.id))

    def test_order_list_excludes_contact_snapshot_fields(self):
        self.client.force_authenticate(self.user)

        response = self.client.get("/orders/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("contact_phone_number", response.data["data"]["items"][0])
        self.assertNotIn("delivery_address", response.data["data"]["items"][0])

    def test_order_creation_rejects_other_users_address(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/orders/",
            {
                "items": [{"product": str(self.secondary_product.id), "quantity": 1}],
                "phone_type": "primary",
                "address_id": str(self.other_address.id),
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("address_id", response.data["errors"])

    def test_first_order_seeds_missing_phone_and_address(self):
        first_time_user = User.objects.create_user(email="first@example.com", password="FirstPass123!", role=Role.USER)
        self.client.force_authenticate(first_time_user)

        response = self.client.post(
            "/orders/",
            {
                "items": [{"product": str(self.secondary_product.id), "quantity": 1}],
                "phone_number": "9000012345",
                "address": {
                    "label": "work",
                    "block_number": "21",
                    "house_name": "New Residency",
                    "street_area": "Andheri East",
                    "landmark": "Metro",
                    "state": str(self.state.id),
                    "city": str(self.city.id),
                    "pincode": str(self.pincode.id),
                },
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        first_time_user.refresh_from_db()
        self.assertEqual(first_time_user.primary_phone_number, "9000012345")
        seeded_address = UserAddress.objects.get(user=first_time_user, is_deleted=False)
        self.assertEqual(seeded_address.label, "")
        self.assertEqual(response.data["data"]["delivery_address"]["label"], "")

    def test_order_creation_requires_saved_phone_when_user_already_has_one(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/orders/",
            {
                "items": [{"product": str(self.secondary_product.id), "quantity": 1}],
                "phone_number": "9000012345",
                "address_id": str(self.address.id),
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("phone_type", response.data["errors"])

    def test_order_creation_seeds_only_missing_address_when_phone_exists(self):
        phone_only_user = User.objects.create_user(
            email="phoneonly@example.com",
            password="PhoneOnly123!",
            role=Role.USER,
            primary_phone_number="9111111111",
        )
        self.client.force_authenticate(phone_only_user)

        response = self.client.post(
            "/orders/",
            {
                "items": [{"product": str(self.secondary_product.id), "quantity": 1}],
                "phone_type": "primary",
                "address": {
                    "block_number": "55",
                    "house_name": "Palm Court",
                    "street_area": "Powai",
                    "state": str(self.state.id),
                    "city": str(self.city.id),
                    "pincode": str(self.pincode.id),
                },
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(UserAddress.objects.filter(user=phone_only_user, is_deleted=False).count(), 1)
        self.assertEqual(response.data["data"]["contact_phone_number"], "9111111111")

    def test_order_snapshot_is_immutable_after_address_update(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/orders/",
            {
                "items": [{"product": str(self.secondary_product.id), "quantity": 1}],
                "phone_type": "primary",
                "address_id": str(self.address.id),
            },
            format="json",
        )
        created_order_id = response.data["data"]["id"]
        self.address.label = "updated-home"
        self.address.house_name = "Changed House"
        self.address.save(update_fields=["label", "house_name", "updated_at"])

        detail_response = self.client.get(f"/orders/{created_order_id}/")

        self.assertEqual(detail_response.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_response.data["data"]["delivery_address"]["label"], "home")
        self.assertEqual(detail_response.data["data"]["delivery_address"]["house_name"], "Sea View")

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

    def test_status_update_logs_but_succeeds_when_email_fails(self):
        self.client.force_authenticate(self.manager)

        with patch("orders.serializers.send_order_status_email", side_effect=RuntimeError("Mail transport failed")):
            with self.assertLogs("orders", level="ERROR") as captured_logs:
                response = self.client.patch(
                    f"/orders/{self.order.id}/status/",
                    {"status": OrderStatus.CONFIRMED},
                    format="json",
                )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["data"]["status"], OrderStatus.CONFIRMED)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.CONFIRMED)
        self.assertTrue(any("Order status email delivery failed." in message for message in captured_logs.output))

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

    def test_cancel_logs_but_succeeds_when_email_fails(self):
        self.client.force_authenticate(self.user)
        self.product.stock = 9
        self.product.save(update_fields=["stock", "updated_at"])

        with patch("orders.views.send_order_status_email", side_effect=RuntimeError("Mail transport failed")):
            with self.assertLogs("orders", level="ERROR") as captured_logs:
                response = self.client.post(f"/orders/{self.order.id}/cancel/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["status"], OrderStatus.CANCELLED)
        self.order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.CANCELLED)
        self.assertEqual(self.product.stock, 10)
        self.assertTrue(any("Order cancellation email delivery failed." in message for message in captured_logs.output))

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
            contact_phone_number="9999999999",
            delivery_address={"country_code": "+91", "pincode": {"code": "400001"}},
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
        self.user = User.objects.create_user(
            email="serializer@example.com",
            password="SerializerPass123!",
            role=Role.USER,
            primary_phone_number="9000000000",
        )
        self.state = StateMaster.objects.create(code="DL", name="Delhi")
        self.city = CityMaster.objects.create(state=self.state, name="New Delhi")
        self.pincode = PincodeMaster.objects.create(city=self.city, code="110001")
        self.address = UserAddress.objects.create(
            user=self.user,
            label="home",
            block_number="1",
            house_name="Serializer House",
            street_area="Connaught Place",
            state=self.state,
            city=self.city,
            pincode=self.pincode,
        )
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
            data={
                "items": [{"product": str(self.product.id), "quantity": 1}],
                "phone_type": "primary",
                "address_id": str(self.address.id),
            },
            context={"request": request},
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

        with patch("orders.serializers.OrderItem.objects.create", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                serializer.save()
