from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from products.cache_utils import invalidate_product_cache, make_product_detail_cache_key
from products.models import Product, ProductCategory
# from products.seed_catalog import SEEDED_CATEGORY_COUNT, SEEDED_PRODUCT_COUNT
from user.models import Role, User


class ProductApiTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(email="admin@example.com", password="AdminPass123!", role=Role.ADMIN)
        self.manager = User.objects.create_user(
            email="manager@example.com",
            password="ManagerPass123!",
            role=Role.MANAGER,
        )
        self.user = User.objects.create_user(email="user@example.com", password="UserPass123!", role=Role.USER)
        self.category = ProductCategory.objects.create(name="Electronics", description="Devices")
        self.other_category = ProductCategory.objects.create(name="Books", description="Reading")
        self.product = Product.objects.create(
            name="Laptop",
            description="Portable workstation",
            price=Decimal("1999.99"),
            category=self.category,
            stock=5,
            is_available=True,
        )
        Product.objects.create(
            name="Novel",
            description="Paperback novel",
            price=Decimal("19.99"),
            category=self.other_category,
            stock=20,
            is_available=True,
        )

    def assert_product_response_shape(
        self,
        payload,
        *,
        expected_name,
        expected_description,
        expected_category,
        expected_stock=None,
        stock_visible=True,
    ):
        self.assertEqual(payload["name"], expected_name)
        self.assertEqual(payload["description"], expected_description)
        self.assertEqual(payload["category"], {"id": str(expected_category.id), "name": expected_category.name})
        self.assertNotIn("category_id", payload)
        self.assertNotIn("category_name", payload)
        self.assertEqual(set(payload["category"].keys()), {"id", "name"})
        if stock_visible:
            self.assertEqual(payload["stock"], expected_stock)
        else:
            self.assertNotIn("stock", payload)

    def test_product_list_supports_filters_search_and_pagination(self):
        self.client.force_authenticate(self.user)
        response = self.client.get(f"/products/?category={self.category.id}&search=Laptop&page=1&page_size=1")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["pagination"]["total_items"], 1)
        self.assert_product_response_shape(
            response.data["data"]["items"][0],
            expected_name="Laptop",
            expected_description="Portable workstation",
            expected_category=self.category,
            stock_visible=False,
        )

    def test_product_detail_is_cached(self):
        self.client.force_authenticate(self.user)
        response = self.client.get(f"/products/{self.product.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assert_product_response_shape(
            response.data["data"],
            expected_name="Laptop",
            expected_description="Portable workstation",
            expected_category=self.category,
            stock_visible=False,
        )
        cache_key = make_product_detail_cache_key(self.product.id, "user")
        self.assertIsNotNone(cache.get(cache_key))

    def test_product_detail_logs_and_returns_global_500_when_cache_read_fails(self):
        self.client.force_authenticate(self.user)

        with patch("products.views.cache") as mocked_cache:
            mocked_cache.get.side_effect = RuntimeError("Redis unavailable")
            with self.assertLogs("products", level="ERROR") as captured_logs:
                response = self.client.get(f"/products/{self.product.id}/")

        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertEqual(response.data["message"], "An unexpected error occurred.")
        self.assertEqual(response.data["errors"]["detail"], "Internal server error.")
        self.assertTrue(any("Product detail retrieval failed." in message for message in captured_logs.output))

    @override_settings(REDIS_ENABLED=False)
    def test_product_list_fetches_from_database_without_cache_when_redis_disabled(self):
        self.client.force_authenticate(self.user)

        with patch("products.views.cache") as mocked_cache:
            response = self.client.get(f"/products/?category={self.category.id}&search=Laptop&page=1&page_size=1")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["pagination"]["total_items"], 1)
        self.assert_product_response_shape(
            response.data["data"]["items"][0],
            expected_name="Laptop",
            expected_description="Portable workstation",
            expected_category=self.category,
            stock_visible=False,
        )
        mocked_cache.get.assert_not_called()
        mocked_cache.set.assert_not_called()

    @override_settings(REDIS_ENABLED=False)
    def test_product_detail_fetches_from_database_without_cache_when_redis_disabled(self):
        self.client.force_authenticate(self.user)

        with patch("products.views.cache") as mocked_cache:
            response = self.client.get(f"/products/{self.product.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assert_product_response_shape(
            response.data["data"],
            expected_name="Laptop",
            expected_description="Portable workstation",
            expected_category=self.category,
            stock_visible=False,
        )
        mocked_cache.get.assert_not_called()
        mocked_cache.set.assert_not_called()

    @override_settings(REDIS_ENABLED=False)
    def test_product_cache_invalidation_is_noop_when_redis_disabled(self):
        with patch("products.cache_utils.cache") as mocked_cache:
            self.assertTrue(invalidate_product_cache(scope="all"))

        mocked_cache.get.assert_not_called()
        mocked_cache.set.assert_not_called()

    def test_manager_can_create_product(self):
        self.client.force_authenticate(self.manager)
        payload = {
            "name": "Monitor",
            "description": "4K monitor",
            "price": "399.99",
            "category": str(self.category.id),
            "stock": 10,
            "is_available": True,
        }
        response = self.client.post("/products/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assert_product_response_shape(
            response.data["data"],
            expected_name="Monitor",
            expected_description="4K monitor",
            expected_category=self.category,
            expected_stock=10,
        )

    def test_manager_can_partially_update_product_with_normalized_response(self):
        self.client.force_authenticate(self.manager)
        response = self.client.patch(
            f"/products/{self.product.id}/",
            {"stock": 100, "is_available": True},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assert_product_response_shape(
            response.data["data"],
            expected_name="Laptop",
            expected_description="Portable workstation",
            expected_category=self.category,
            expected_stock=100,
        )
        self.assertEqual(response.data["data"]["stock"], 100)
        self.assertTrue(response.data["data"]["is_available"])

    def test_manager_can_fully_update_product_with_normalized_response(self):
        self.client.force_authenticate(self.manager)
        response = self.client.put(
            f"/products/{self.product.id}/",
            {
                "name": "Laptop Pro",
                "description": "Upgraded workstation",
                "price": "2499.99",
                "category": str(self.other_category.id),
                "stock": 8,
                "is_available": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assert_product_response_shape(
            response.data["data"],
            expected_name="Laptop Pro",
            expected_description="Upgraded workstation",
            expected_category=self.other_category,
            expected_stock=8,
        )
        self.assertEqual(response.data["data"]["price"], "2499.99")

    def test_manager_can_view_stock_in_list_response(self):
        self.client.force_authenticate(self.manager)
        response = self.client.get(f"/products/?category={self.category.id}&search=Laptop&page=1&page_size=1")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assert_product_response_shape(
            response.data["data"]["items"][0],
            expected_name="Laptop",
            expected_description="Portable workstation",
            expected_category=self.category,
            expected_stock=5,
        )

    def test_manager_can_view_stock_in_detail_response(self):
        self.client.force_authenticate(self.manager)
        response = self.client.get(f"/products/{self.product.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assert_product_response_shape(
            response.data["data"],
            expected_name="Laptop",
            expected_description="Portable workstation",
            expected_category=self.category,
            expected_stock=5,
        )
        cache_key = make_product_detail_cache_key(self.product.id, "staff")
        self.assertIsNotNone(cache.get(cache_key))

    def test_regular_user_cannot_create_product(self):
        self.client.force_authenticate(self.user)
        payload = {
            "name": "Tablet",
            "description": "Small tablet",
            "price": "299.99",
            "category": str(self.category.id),
            "stock": 10,
            "is_available": True,
        }
        response = self.client.post("/products/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_create_with_zero_stock_forces_is_available_false(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post(
            "/products/",
            {
                "name": "Headphones",
                "description": "Noise cancelling",
                "price": "99.99",
                "category": str(self.category.id),
                "stock": 0,
                "is_available": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(response.data["data"]["is_available"])
        self.assertEqual(response.data["data"]["stock"], 0)

    def test_create_with_zero_stock_defaults_is_available_false(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post(
            "/products/",
            {
                "name": "Mouse",
                "description": "Wireless mouse",
                "price": "49.99",
                "category": str(self.category.id),
                "stock": 0,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(response.data["data"]["is_available"])

    def test_create_with_positive_stock_defaults_is_available_true(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post(
            "/products/",
            {
                "name": "Dock",
                "description": "USB-C dock",
                "price": "129.99",
                "category": str(self.category.id),
                "stock": 4,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["data"]["is_available"])

    def test_create_with_positive_stock_preserves_manual_false(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post(
            "/products/",
            {
                "name": "Charger",
                "description": "Fast charger",
                "price": "29.99",
                "category": str(self.category.id),
                "stock": 6,
                "is_available": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(response.data["data"]["is_available"])

    def test_patch_stock_to_zero_forces_is_available_false(self):
        self.client.force_authenticate(self.manager)
        response = self.client.patch(
            f"/products/{self.product.id}/",
            {"stock": 0, "is_available": True},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["data"]["is_available"])
        self.assertEqual(response.data["data"]["stock"], 0)

    def test_patch_non_stock_fields_keeps_manual_is_available_when_stock_positive(self):
        self.client.force_authenticate(self.manager)
        self.product.is_available = False
        self.product.save(update_fields=["is_available"])

        response = self.client.patch(
            f"/products/{self.product.id}/",
            {"price": "1899.99"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["data"]["is_available"])

    def test_admin_can_soft_delete_product(self):
        self.client.force_authenticate(self.admin)
        response = self.client.delete(f"/products/{self.product.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["data"])
        self.product.refresh_from_db()
        self.assertTrue(self.product.is_deleted)

    def test_category_crud_uses_envelope(self):
        self.client.force_authenticate(self.admin)
        create_response = self.client.post(
            "/products/categories/",
            {"name": "Accessories", "description": "Peripheral devices"},
            format="json",
        )
        list_response = self.client.get("/products/categories/")

        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_response.data["message"], "Category created successfully.")
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertIn("items", list_response.data["data"])

    def test_category_list_supports_explicit_ordering(self):
        self.client.force_authenticate(self.admin)

        ascending_response = self.client.get("/products/categories/?ordering=name")
        descending_response = self.client.get("/products/categories/?ordering=-name")

        self.assertEqual(ascending_response.status_code, status.HTTP_200_OK)
        self.assertEqual(descending_response.status_code, status.HTTP_200_OK)
        self.assertEqual(ascending_response.data["data"]["items"][0]["name"], "Books")
        self.assertEqual(descending_response.data["data"]["items"][0]["name"], "Electronics")


class ProductModelTests(APITestCase):
    def test_product_category_and_product_use_soft_delete_and_unix_timestamps(self):
        category = ProductCategory.objects.create(name="Hardware", description="Physical")
        product = Product.objects.create(
            name="Keyboard",
            description="Mechanical keyboard",
            price=Decimal("149.99"),
            category=category,
            stock=12,
            is_available=True,
        )

        product.soft_delete()

        self.assertEqual(Product.objects.filter(id=product.id).count(), 0)
        self.assertEqual(Product.all_objects.filter(id=product.id, is_deleted=True).count(), 1)
        self.assertIsInstance(category.created_at, int)
        self.assertIsInstance(product.updated_at, int)


# class ProductCatalogSeedCommandTests(APITestCase):
#     def test_seed_product_catalog_creates_realistic_catalog(self):
#         output = StringIO()

#         call_command("seed_product_catalog", stdout=output)

#         self.assertGreaterEqual(ProductCategory.objects.count(), 31)
#         self.assertGreaterEqual(Product.objects.count(), 101)
#         self.assertEqual(ProductCategory.objects.count(), SEEDED_CATEGORY_COUNT)
#         self.assertEqual(Product.objects.count(), SEEDED_PRODUCT_COUNT)
#         self.assertEqual(Product.objects.filter(category__isnull=False).count(), SEEDED_PRODUCT_COUNT)
#         self.assertEqual(Product.objects.filter(price__gt=0).count(), SEEDED_PRODUCT_COUNT)
#         self.assertEqual(Product.objects.filter(stock__lt=0).count(), 0)
#         self.assertEqual(Product.objects.filter(stock=0, is_available=True).count(), 0)
#         self.assertIn("Catalog seeded successfully.", output.getvalue())

#     def test_seed_product_catalog_replaces_existing_catalog(self):
#         legacy_category = ProductCategory.objects.create(name="Legacy Category", description="Old data")
#         Product.objects.create(
#             name="Legacy Product",
#             description="Old product that should be removed",
#             price=Decimal("99.99"),
#             category=legacy_category,
#             stock=3,
#             is_available=True,
#         )

#         call_command("seed_product_catalog")
#         call_command("seed_product_catalog")

#         self.assertFalse(ProductCategory.objects.filter(name="Legacy Category").exists())
#         self.assertFalse(Product.objects.filter(name="Legacy Product").exists())
#         self.assertEqual(ProductCategory.objects.count(), SEEDED_CATEGORY_COUNT)
#         self.assertEqual(Product.objects.count(), SEEDED_PRODUCT_COUNT)
