import logging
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


logger = logging.getLogger(__name__)


@extend_schema(tags=["Shopping"])
class CartView(GenericAPIView):
    """Manage the authenticated user's shopping cart."""

    permission_classes = [IsAuthenticated]
    serializer_class = CartItemWriteSerializer

    def get_queryset(self):
        """Return the current user's cart items with product data preloaded."""
        return CartItem.objects.select_related("product__category").filter(user=self.request.user)

    def get(self, request, *args, **kwargs):
        """Return the user's cart items and the computed cart total."""
        items = list(self.get_queryset())
        serializer = CartItemReadSerializer(items, many=True)
        total_amount = sum((item.product.price * item.quantity for item in items), start=Decimal("0.00"))
        return success_response(
            "Cart retrieved successfully.",
            data={"items": serializer.data, "total_amount": total_amount},
        )

    def post(self, request, *args, **kwargs):
        """Add an item to the cart or restore an existing soft-deleted cart entry."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.validated_data["product"]
        quantity = serializer.validated_data["quantity"]

        try:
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
                # Restoring the row keeps cart history stable instead of creating duplicates.
                cart_item.is_deleted = False
                cart_item.quantity = quantity
                cart_item.save(update_fields=["is_deleted", "quantity", "updated_at"])
            else:
                cart_item = CartItem.objects.create(user=request.user, product=product, quantity=quantity)
        except Exception:
            logger.exception(
                "Cart add/update failed.",
                extra={"api": "add_to_cart", "user_id": str(request.user.id), "product_id": str(product.id)},
            )
            raise

        output = CartItemReadSerializer(cart_item).data
        return success_response("Item added to cart successfully.", data=output, status_code=status.HTTP_201_CREATED)


@extend_schema(tags=["Shopping"])
class CartItemDetailView(GenericAPIView):
    """Update or remove a single cart line item for the authenticated user."""

    permission_classes = [IsAuthenticated]
    serializer_class = CartItemWriteSerializer

    def get_object(self, product_id):
        """Return the user's cart item for the requested product id, if it exists."""
        return CartItem.objects.select_related("product__category").filter(user=self.request.user, product_id=product_id).first()

    def patch(self, request, product_id, *args, **kwargs):
        """Replace the quantity for a cart item referenced by product id."""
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

        try:
            cart_item.quantity = quantity
            cart_item.save(update_fields=["quantity", "updated_at"])
        except Exception:
            logger.exception(
                "Cart item update failed.",
                extra={"api": "update_cart_item", "user_id": str(request.user.id), "product_id": str(product_id)},
            )
            raise
        return success_response("Cart item updated successfully.", data=CartItemReadSerializer(cart_item).data)

    def delete(self, request, product_id, *args, **kwargs):
        """Soft delete the requested cart item for the authenticated user."""
        cart_item = self.get_object(product_id)
        if not cart_item:
            return error_response("Cart item not found.", status_code=status.HTTP_404_NOT_FOUND)

        try:
            cart_item.soft_delete()
        except Exception:
            logger.exception(
                "Cart item deletion failed.",
                extra={"api": "delete_cart_item", "user_id": str(request.user.id), "product_id": str(product_id)},
            )
            raise
        return success_response("Cart item removed successfully.", data=None)


@extend_schema(tags=["Shopping"])
class WishlistView(GenericAPIView):
    """Manage the authenticated user's wishlist."""

    permission_classes = [IsAuthenticated]
    serializer_class = WishlistItemWriteSerializer

    def get_queryset(self):
        """Return wishlist items scoped to the authenticated user."""
        return WishlistItem.objects.select_related("product__category").filter(user=self.request.user)

    def get(self, request, *args, **kwargs):
        """Return all wishlist items for the current user."""
        serializer = WishlistItemReadSerializer(self.get_queryset(), many=True)
        return success_response("Wishlist retrieved successfully.", data=serializer.data)

    def post(self, request, *args, **kwargs):
        """Add a product to the wishlist or restore a soft-deleted wishlist row."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.validated_data["product"]

        try:
            wishlist_item = WishlistItem.all_objects.filter(user=request.user, product=product).first()
            if wishlist_item and wishlist_item.is_deleted:
                wishlist_item.is_deleted = False
                wishlist_item.save(update_fields=["is_deleted", "updated_at"])
            elif not wishlist_item:
                wishlist_item = WishlistItem.objects.create(user=request.user, product=product)
        except Exception:
            logger.exception(
                "Wishlist update failed.",
                extra={"api": "add_to_wishlist", "user_id": str(request.user.id), "product_id": str(product.id)},
            )
            raise

        return success_response(
            "Item added to wishlist successfully.",
            data=WishlistItemReadSerializer(wishlist_item).data,
            status_code=status.HTTP_201_CREATED,
        )


@extend_schema(tags=["Shopping"])
class WishlistItemDetailView(GenericAPIView):
    """Remove a single product from the authenticated user's wishlist."""

    permission_classes = [IsAuthenticated]

    def delete(self, request, product_id, *args, **kwargs):
        """Soft delete the requested wishlist item when it exists."""
        wishlist_item = WishlistItem.objects.filter(user=request.user, product_id=product_id).first()
        if not wishlist_item:
            return error_response("Wishlist item not found.", status_code=status.HTTP_404_NOT_FOUND)

        try:
            wishlist_item.soft_delete()
        except Exception:
            logger.exception(
                "Wishlist item deletion failed.",
                extra={"api": "delete_wishlist_item", "user_id": str(request.user.id), "product_id": str(product_id)},
            )
            raise
        return success_response("Wishlist item removed successfully.", data=None)
