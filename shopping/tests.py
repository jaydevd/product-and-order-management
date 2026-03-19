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

    def create_product(self, suffix, *, price="100.00", stock=20):
        return Product.objects.create(
            name=f"Product {suffix}",
            description=f"Description {suffix}",
            price=Decimal(price),
            category=self.category,
            stock=stock,
            is_available=True,
        )

    def assert_pagination_metadata(self, payload, *, page, page_size, total_items, total_pages, has_next, has_previous):
        self.assertEqual(
            payload["pagination"],
            {
                "page": page,
                "page_size": page_size,
                "total_items": total_items,
                "total_pages": total_pages,
                "has_next": has_next,
                "has_previous": has_previous,
            },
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
        self.assertEqual(response.data["data"]["items"], [])
        self.assertEqual(response.data["data"]["total_amount"], Decimal("0.00"))
        self.assert_pagination_metadata(
            response.data["data"],
            page=1,
            page_size=10,
            total_items=0,
            total_pages=1,
            has_next=False,
            has_previous=False,
        )

    def test_cart_list_is_paginated_and_total_amount_covers_full_cart(self):
        self.client.force_authenticate(self.user)
        expected_total = Decimal("0.00")

        for index in range(12):
            product = self.create_product(index, price=f"{index + 1}.00")
            CartItem.objects.create(user=self.user, product=product, quantity=index + 1)
            expected_total += Decimal(index + 1) * Decimal(index + 1)

        response = self.client.get("/shopping/cart/?page=2&page_size=5")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["data"]["items"]), 5)
        self.assertEqual(response.data["data"]["total_amount"], expected_total)
        self.assert_pagination_metadata(
            response.data["data"],
            page=2,
            page_size=5,
            total_items=12,
            total_pages=3,
            has_next=True,
            has_previous=True,
        )

    def test_cart_list_supports_ordering_by_product_name_and_price(self):
        self.client.force_authenticate(self.user)
        alpha = self.create_product("Alpha", price="300.00")
        zulu = self.create_product("Zulu", price="50.00")
        CartItem.objects.create(user=self.user, product=zulu, quantity=1)
        CartItem.objects.create(user=self.user, product=alpha, quantity=1)

        name_response = self.client.get("/shopping/cart/?ordering=product__name")
        price_response = self.client.get("/shopping/cart/?ordering=-product__price")

        self.assertEqual(name_response.status_code, status.HTTP_200_OK)
        self.assertEqual(price_response.status_code, status.HTTP_200_OK)
        self.assertEqual(name_response.data["data"]["items"][0]["product"]["name"], "Product Alpha")
        self.assertEqual(price_response.data["data"]["items"][0]["product"]["name"], "Product Alpha")

    def test_cart_list_keeps_default_newest_first_without_ordering_param(self):
        self.client.force_authenticate(self.user)
        older_product = self.create_product("Older", price="20.00")
        newer_product = self.create_product("Newer", price="30.00")
        CartItem.objects.create(user=self.user, product=older_product, quantity=1, created_at=1773662400, updated_at=1773662400)
        CartItem.objects.create(user=self.user, product=newer_product, quantity=1, created_at=1773662500, updated_at=1773662500)

        response = self.client.get("/shopping/cart/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["items"][0]["product"]["name"], "Product Newer")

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

    def test_empty_wishlist_returns_paginated_payload(self):
        self.client.force_authenticate(self.user)

        response = self.client.get("/shopping/wishlist/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["items"], [])
        self.assert_pagination_metadata(
            response.data["data"],
            page=1,
            page_size=10,
            total_items=0,
            total_pages=1,
            has_next=False,
            has_previous=False,
        )

    def test_wishlist_list_is_paginated_and_user_scoped(self):
        self.client.force_authenticate(self.user)
        other_product = self.create_product("other")
        WishlistItem.objects.create(user=self.other_user, product=other_product)

        for index in range(11):
            WishlistItem.objects.create(user=self.user, product=self.create_product(f"wish-{index}", price="25.00"))

        response = self.client.get("/shopping/wishlist/?page=2&page_size=4")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["data"]["items"]), 4)
        self.assertTrue(all(item["product"]["name"].startswith("Product wish-") for item in response.data["data"]["items"]))
        self.assert_pagination_metadata(
            response.data["data"],
            page=2,
            page_size=4,
            total_items=11,
            total_pages=3,
            has_next=True,
            has_previous=True,
        )

    def test_wishlist_list_supports_ordering_by_product_name_and_price(self):
        self.client.force_authenticate(self.user)
        alpha = self.create_product("Alpha Wish", price="300.00")
        zulu = self.create_product("Zulu Wish", price="50.00")
        WishlistItem.objects.create(user=self.user, product=zulu)
        WishlistItem.objects.create(user=self.user, product=alpha)

        name_response = self.client.get("/shopping/wishlist/?ordering=product__name")
        price_response = self.client.get("/shopping/wishlist/?ordering=-product__price")

        self.assertEqual(name_response.status_code, status.HTTP_200_OK)
        self.assertEqual(price_response.status_code, status.HTTP_200_OK)
        self.assertEqual(name_response.data["data"]["items"][0]["product"]["name"], "Product Alpha Wish")
        self.assertEqual(price_response.data["data"]["items"][0]["product"]["name"], "Product Alpha Wish")

    def test_wishlist_list_keeps_default_newest_first_without_ordering_param(self):
        self.client.force_authenticate(self.user)
        older_product = self.create_product("Older Wish", price="20.00")
        newer_product = self.create_product("Newer Wish", price="30.00")
        WishlistItem.objects.create(user=self.user, product=older_product, created_at=1773662400, updated_at=1773662400)
        WishlistItem.objects.create(user=self.user, product=newer_product, created_at=1773662500, updated_at=1773662500)

        response = self.client.get("/shopping/wishlist/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["items"][0]["product"]["name"], "Product Newer Wish")
