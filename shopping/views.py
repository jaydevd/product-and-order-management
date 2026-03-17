from decimal import Decimal

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import IsAuthenticated

from common.responses import error_response, success_response
from shopping.models import CartItem, WishlistItem
from shopping.serializers import (
    CartItemReadSerializer,
    CartItemWriteSerializer,
    WishlistItemReadSerializer,
    WishlistItemWriteSerializer,
)


@extend_schema(tags=["Shopping"])
class CartView(GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = CartItemWriteSerializer

    def get_queryset(self):
        return CartItem.objects.select_related("product__category").filter(user=self.request.user)

    def get(self, request, *args, **kwargs):
        items = list(self.get_queryset())
        serializer = CartItemReadSerializer(items, many=True)
        total_amount = sum((item.product.price * item.quantity for item in items), start=Decimal("0.00"))
        return success_response(
            "Cart retrieved successfully.",
            data={"items": serializer.data, "total_amount": total_amount},
        )

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.validated_data["product"]
        quantity = serializer.validated_data["quantity"]

        cart_item = CartItem.all_objects.filter(user=request.user, product=product).first()
        if cart_item and not cart_item.is_deleted:
            new_quantity = cart_item.quantity + quantity
            if product.stock < new_quantity:
                return error_response(
                    f"Only {product.stock} item(s) available in stock.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    errors={"quantity": [f"Only {product.stock} item(s) available in stock."]},
                )
            cart_item.quantity = new_quantity
            cart_item.save(update_fields=["quantity", "updated_at"])
        elif cart_item:
            cart_item.is_deleted = False
            cart_item.quantity = quantity
            cart_item.save(update_fields=["is_deleted", "quantity", "updated_at"])
        else:
            cart_item = CartItem.objects.create(user=request.user, product=product, quantity=quantity)

        output = CartItemReadSerializer(cart_item).data
        return success_response("Item added to cart successfully.", data=output, status_code=status.HTTP_201_CREATED)


@extend_schema(tags=["Shopping"])
class CartItemDetailView(GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = CartItemWriteSerializer

    def get_object(self, product_id):
        return CartItem.objects.select_related("product__category").filter(user=self.request.user, product_id=product_id).first()

    def patch(self, request, product_id, *args, **kwargs):
        cart_item = self.get_object(product_id)
        if not cart_item:
            return error_response("Cart item not found.", status_code=status.HTTP_404_NOT_FOUND)

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.validated_data["product"]
        quantity = serializer.validated_data["quantity"]

        if str(product.id) != str(product_id):
            return error_response(
                "Product in payload does not match the URL.",
                status_code=status.HTTP_400_BAD_REQUEST,
                errors={"product_id": ["Product in payload does not match the URL."]},
            )

        cart_item.quantity = quantity
        cart_item.save(update_fields=["quantity", "updated_at"])
        return success_response("Cart item updated successfully.", data=CartItemReadSerializer(cart_item).data)

    def delete(self, request, product_id, *args, **kwargs):
        cart_item = self.get_object(product_id)
        if not cart_item:
            return error_response("Cart item not found.", status_code=status.HTTP_404_NOT_FOUND)

        cart_item.soft_delete()
        return success_response("Cart item removed successfully.", data=None)


@extend_schema(tags=["Shopping"])
class WishlistView(GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = WishlistItemWriteSerializer

    def get_queryset(self):
        return WishlistItem.objects.select_related("product__category").filter(user=self.request.user)

    def get(self, request, *args, **kwargs):
        serializer = WishlistItemReadSerializer(self.get_queryset(), many=True)
        return success_response("Wishlist retrieved successfully.", data=serializer.data)

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.validated_data["product"]

        wishlist_item = WishlistItem.all_objects.filter(user=request.user, product=product).first()
        if wishlist_item and wishlist_item.is_deleted:
            wishlist_item.is_deleted = False
            wishlist_item.save(update_fields=["is_deleted", "updated_at"])
        elif not wishlist_item:
            wishlist_item = WishlistItem.objects.create(user=request.user, product=product)

        return success_response(
            "Item added to wishlist successfully.",
            data=WishlistItemReadSerializer(wishlist_item).data,
            status_code=status.HTTP_201_CREATED,
        )


@extend_schema(tags=["Shopping"])
class WishlistItemDetailView(GenericAPIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, product_id, *args, **kwargs):
        wishlist_item = WishlistItem.objects.filter(user=request.user, product_id=product_id).first()
        if not wishlist_item:
            return error_response("Wishlist item not found.", status_code=status.HTTP_404_NOT_FOUND)

        wishlist_item.soft_delete()
        return success_response("Wishlist item removed successfully.", data=None)
