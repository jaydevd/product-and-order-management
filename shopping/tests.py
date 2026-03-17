from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from products.models import Product, ProductCategory
from shopping.models import CartItem, WishlistItem
from user.models import Role, User


class ShoppingApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="shopper@example.com", password="UserPass123!", role=Role.USER)
        self.other_user = User.objects.create_user(
            email="other-shopper@example.com",
            password="UserPass123!",
            role=Role.USER,
        )
        self.category = ProductCategory.objects.create(name="Shopping Category", description="Shopping")
        self.product = Product.objects.create(
            name="Tablet",
            description="Portable tablet",
            price=Decimal("499.00"),
            category=self.category,
            stock=5,
            is_available=True,
        )

    def test_user_can_add_update_and_remove_cart_item(self):
        self.client.force_authenticate(self.user)

        add_response = self.client.post(
            "/shopping/cart/",
            {"product_id": str(self.product.id), "quantity": 2},
            format="json",
        )
        self.assertEqual(add_response.status_code, status.HTTP_201_CREATED)

        update_response = self.client.patch(
            f"/shopping/cart/{self.product.id}/",
            {"product_id": str(self.product.id), "quantity": 3},
            format="json",
        )
        self.assertEqual(update_response.status_code, status.HTTP_200_OK)
        self.assertEqual(update_response.data["data"]["quantity"], 3)

        remove_response = self.client.delete(f"/shopping/cart/{self.product.id}/")
        self.assertEqual(remove_response.status_code, status.HTTP_200_OK)
        self.assertFalse(CartItem.objects.filter(user=self.user, product=self.product).exists())

    def test_cart_is_user_scoped(self):
        CartItem.objects.create(user=self.other_user, product=self.product, quantity=1)
        self.client.force_authenticate(self.user)

        response = self.client.get("/shopping/cart/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["data"]["items"]), 0)

    def test_user_can_add_and_remove_wishlist_item(self):
        self.client.force_authenticate(self.user)

        add_response = self.client.post(
            "/shopping/wishlist/",
            {"product_id": str(self.product.id)},
            format="json",
        )
        self.assertEqual(add_response.status_code, status.HTTP_201_CREATED)

        remove_response = self.client.delete(f"/shopping/wishlist/{self.product.id}/")
        self.assertEqual(remove_response.status_code, status.HTTP_200_OK)
        self.assertFalse(WishlistItem.objects.filter(user=self.user, product=self.product).exists())

    def test_duplicate_wishlist_add_is_idempotent(self):
        WishlistItem.objects.create(user=self.user, product=self.product)
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/shopping/wishlist/",
            {"product_id": str(self.product.id)},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(WishlistItem.objects.filter(user=self.user, product=self.product).count(), 1)

