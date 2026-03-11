from decimal import Decimal

from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APITestCase

from products.cache_utils import make_product_detail_cache_key
from products.models import Product, ProductCategory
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

    def test_product_list_supports_filters_search_and_pagination(self):
        self.client.force_authenticate(self.user)
        response = self.client.get(f"/products/?category={self.category.id}&search=Laptop&page=1&page_size=1")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["pagination"]["total_items"], 1)
        self.assertEqual(response.data["data"]["items"][0]["name"], "Laptop")

    def test_product_detail_is_cached(self):
        self.client.force_authenticate(self.user)
        response = self.client.get(f"/products/{self.product.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        cache_key = make_product_detail_cache_key(self.product.id)
        self.assertIsNotNone(cache.get(cache_key))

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
        self.assertEqual(response.data["data"]["name"], "Monitor")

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

    def test_admin_can_soft_delete_product(self):
        self.client.force_authenticate(self.admin)
        response = self.client.delete(f"/products/{self.product.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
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
