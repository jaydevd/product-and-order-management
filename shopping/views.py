import logging
from decimal import Decimal

from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import serializers, status
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import IsAuthenticated

from common.responses import error_response, success_response
from common.swagger import (
    build_error_envelope_serializer,
    build_paginated_success_envelope_serializer,
    build_success_envelope_serializer,
    openapi_example,
    response_with_examples,
)
from common.views import ResponseEnvelopeMixin
from shopping.models import CartItem, WishlistItem
from shopping.serializers import (
    CartItemReadSerializer,
    CartItemWriteSerializer,
    WishlistItemReadSerializer,
    WishlistItemWriteSerializer,
)


logger = logging.getLogger(__name__)


cart_list_response_serializer = build_paginated_success_envelope_serializer(
    name="CartListResponseEnvelope",
    item_serializer=CartItemReadSerializer(many=True),
    extra_fields={
        "total_amount": serializers.DecimalField(max_digits=12, decimal_places=2),
    },
)
cart_item_response_serializer = build_success_envelope_serializer(
    name="CartItemResponseEnvelope",
    data_serializer=CartItemReadSerializer,
)
wishlist_list_response_serializer = build_paginated_success_envelope_serializer(
    name="WishlistListResponseEnvelope",
    item_serializer=WishlistItemReadSerializer(many=True),
)
wishlist_item_response_serializer = build_success_envelope_serializer(
    name="WishlistItemResponseEnvelope",
    data_serializer=WishlistItemReadSerializer,
)
null_success_response_serializer = build_success_envelope_serializer(
    name="ShoppingNullSuccessResponseEnvelope",
)
validation_error_response_serializer = build_error_envelope_serializer("ShoppingValidationErrorResponseEnvelope")
auth_error_response_serializer = build_error_envelope_serializer("ShoppingAuthenticationErrorResponseEnvelope")
not_found_error_response_serializer = build_error_envelope_serializer("ShoppingNotFoundErrorResponseEnvelope")
business_error_response_serializer = build_error_envelope_serializer("ShoppingBusinessErrorResponseEnvelope")

cart_item_example = {
    "id": 12,
    "product": {
        "id": "6bf4fd8f-9b7b-4b1f-944b-1e8d6a2eb8b8",
        "name": "4K Monitor",
        "description": "27 inch IPS display",
        "unit_price": "399.99",
        "category": {
            "id": "3d2d5a9a-1111-4c11-9999-1d5f61234567",
            "name": "Electronics",
        },
    },
    "quantity": 2,
    "line_total": "799.98",
    "created_at": 1773500000,
    "updated_at": 1773500000,
}

wishlist_item_example = {
    "id": 7,
    "product": {
        "id": "6bf4fd8f-9b7b-4b1f-944b-1e8d6a2eb8b8",
        "name": "4K Monitor",
        "description": "27 inch IPS display",
        "unit_price": "399.99",
        "category": {
            "id": "3d2d5a9a-1111-4c11-9999-1d5f61234567",
            "name": "Electronics",
        },
    },
    "created_at": 1773500100,
    "updated_at": 1773500100,
}

auth_error_example = openapi_example(
    "ShoppingAuthenticationError",
    {
        "status": 401,
        "data": None,
        "message": "Authentication credentials were not provided or are invalid.",
        "errors": {
            "detail": "Authentication credentials were not provided."
        },
    },
    "Authentication error response",
    status_codes=["401"],
)
validation_error_example = openapi_example(
    "ShoppingValidationError",
    {
        "status": 400,
        "data": None,
        "message": "Validation error. Please check your input.",
        "errors": {
            "quantity": ["Ensure this value is greater than or equal to 1."],
        },
    },
    "Validation error response",
    status_codes=["400"],
)
not_found_error_example = openapi_example(
    "ShoppingNotFoundError",
    {
        "status": 404,
        "data": None,
        "message": "The requested resource was not found.",
        "errors": {
            "detail": "Cart item not found."
        },
    },
    "Not found response",
    status_codes=["404"],
)


@extend_schema_view(
    get=extend_schema(
        tags=["Shopping"],
        responses={
            200: response_with_examples(
                cart_list_response_serializer,
                "Cart list response.",
                openapi_example(
                    "CartListSuccess",
                    {
                        "status": 200,
                        "message": "Cart retrieved successfully.",
                        "data": {
                            "items": [cart_item_example],
                            "pagination": {
                                "page": 1,
                                "page_size": 10,
                                "total_items": 1,
                                "total_pages": 1,
                                "has_next": False,
                                "has_previous": False,
                            },
                            "total_amount": "799.98",
                        },
                    },
                    "Cart list success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(
                auth_error_response_serializer,
                "Authentication error response.",
                auth_error_example,
            ),
        },
    ),
    post=extend_schema(
        tags=["Shopping"],
        responses={
            201: response_with_examples(
                cart_item_response_serializer,
                "Cart add response.",
                openapi_example(
                    "CartCreateSuccess",
                    {
                        "status": 201,
                        "message": "Item added to cart successfully.",
                        "data": cart_item_example,
                    },
                    "Cart add success response",
                    status_codes=["201"],
                ),
            ),
            400: response_with_examples(
                business_error_response_serializer,
                "Cart validation and stock error response.",
                validation_error_example,
                openapi_example(
                    "CartStockError",
                    {
                        "status": 400,
                        "data": None,
                        "message": "Only 1 item(s) available in stock.",
                        "errors": {
                            "quantity": ["Only 1 item(s) available in stock."],
                        },
                    },
                    "Cart stock mismatch response",
                    status_codes=["400"],
                ),
            ),
            401: response_with_examples(
                auth_error_response_serializer,
                "Authentication error response.",
                auth_error_example,
            ),
        },
    ),
)
class CartView(ResponseEnvelopeMixin, GenericAPIView):
    """Manage the authenticated user's shopping cart."""

    permission_classes = [IsAuthenticated]
    serializer_class = CartItemWriteSerializer
    ordering_fields = ("created_at", "updated_at", "quantity", "product__name", "product__price")
    ordering = ("-created_at",)

    def get_queryset(self):
        """Return the current user's cart items with product data preloaded."""
        return CartItem.objects.select_related("product__category").filter(user=self.request.user).order_by("-created_at")

    def get(self, request, *args, **kwargs):
        """Return the user's paginated cart items and the full cart total."""
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        serializer = CartItemReadSerializer(page, many=True)
        total_expression = ExpressionWrapper(
            F("quantity") * F("product__price"),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        )
        total_amount = queryset.aggregate(total_amount=Sum(total_expression))["total_amount"] or Decimal("0.00")
        payload = self.paginator.get_paginated_payload(serializer.data)
        payload["total_amount"] = total_amount
        return success_response("Cart retrieved successfully.", data=payload)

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


@extend_schema_view(
    patch=extend_schema(
        tags=["Shopping"],
        responses={
            200: response_with_examples(
                cart_item_response_serializer,
                "Cart item update response.",
                openapi_example(
                    "CartUpdateSuccess",
                    {
                        "status": 200,
                        "message": "Cart item updated successfully.",
                        "data": {
                            **cart_item_example,
                            "quantity": 1,
                            "line_total": "399.99",
                            "updated_at": 1773500200,
                        },
                    },
                    "Cart update success response",
                    status_codes=["200"],
                ),
            ),
            400: response_with_examples(
                business_error_response_serializer,
                "Cart item validation/business response.",
                validation_error_example,
                openapi_example(
                    "CartProductMismatch",
                    {
                        "status": 400,
                        "data": None,
                        "message": "Product in payload does not match the URL.",
                        "errors": {
                            "product_id": ["Product in payload does not match the URL."],
                        },
                    },
                    "Cart URL/payload mismatch response",
                    status_codes=["400"],
                ),
            ),
            401: response_with_examples(
                auth_error_response_serializer,
                "Authentication error response.",
                auth_error_example,
            ),
            404: response_with_examples(
                not_found_error_response_serializer,
                "Cart item not found response.",
                not_found_error_example,
            ),
        },
    ),
    delete=extend_schema(
        tags=["Shopping"],
        responses={
            200: response_with_examples(
                null_success_response_serializer,
                "Cart delete response.",
                openapi_example(
                    "CartDeleteSuccess",
                    {
                        "status": 200,
                        "message": "Cart item removed successfully.",
                        "data": None,
                    },
                    "Cart delete success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(
                auth_error_response_serializer,
                "Authentication error response.",
                auth_error_example,
            ),
            404: response_with_examples(
                not_found_error_response_serializer,
                "Cart item not found response.",
                not_found_error_example,
            ),
        },
    ),
)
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


@extend_schema_view(
    get=extend_schema(
        tags=["Shopping"],
        responses={
            200: response_with_examples(
                wishlist_list_response_serializer,
                "Wishlist list response.",
                openapi_example(
                    "WishlistListSuccess",
                    {
                        "status": 200,
                        "message": "Wishlist retrieved successfully.",
                        "data": {
                            "items": [wishlist_item_example],
                            "pagination": {
                                "page": 1,
                                "page_size": 10,
                                "total_items": 1,
                                "total_pages": 1,
                                "has_next": False,
                                "has_previous": False,
                            },
                        },
                    },
                    "Wishlist list success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(
                auth_error_response_serializer,
                "Authentication error response.",
                auth_error_example,
            ),
        },
    ),
    post=extend_schema(
        tags=["Shopping"],
        responses={
            201: response_with_examples(
                wishlist_item_response_serializer,
                "Wishlist add response.",
                openapi_example(
                    "WishlistCreateSuccess",
                    {
                        "status": 201,
                        "message": "Item added to wishlist successfully.",
                        "data": wishlist_item_example,
                    },
                    "Wishlist add success response",
                    status_codes=["201"],
                ),
            ),
            400: response_with_examples(
                validation_error_response_serializer,
                "Wishlist validation response.",
                openapi_example(
                    "WishlistValidationError",
                    {
                        "status": 400,
                        "data": None,
                        "message": "Validation error. Please check your input.",
                        "errors": {
                            "product_id": ["Product is not available."],
                        },
                    },
                    "Wishlist validation error response",
                    status_codes=["400"],
                ),
            ),
            401: response_with_examples(
                auth_error_response_serializer,
                "Authentication error response.",
                auth_error_example,
            ),
        },
    ),
)
class WishlistView(ResponseEnvelopeMixin, GenericAPIView):
    """Manage the authenticated user's wishlist."""

    permission_classes = [IsAuthenticated]
    serializer_class = WishlistItemWriteSerializer
    ordering_fields = ("created_at", "updated_at", "product__name", "product__price")
    ordering = ("-created_at",)

    def get_queryset(self):
        """Return wishlist items scoped to the authenticated user."""
        return WishlistItem.objects.select_related("product__category").filter(user=self.request.user).order_by("-created_at")

    def get(self, request, *args, **kwargs):
        """Return the current user's paginated wishlist items."""
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        serializer = WishlistItemReadSerializer(page, many=True)
        return self.paginated_response(self.paginator, serializer.data, "Wishlist retrieved successfully.")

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


@extend_schema_view(
    delete=extend_schema(
        tags=["Shopping"],
        responses={
            200: response_with_examples(
                null_success_response_serializer,
                "Wishlist delete response.",
                openapi_example(
                    "WishlistDeleteSuccess",
                    {
                        "status": 200,
                        "message": "Wishlist item removed successfully.",
                        "data": None,
                    },
                    "Wishlist delete success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(
                auth_error_response_serializer,
                "Authentication error response.",
                auth_error_example,
            ),
            404: response_with_examples(
                not_found_error_response_serializer,
                "Wishlist item not found response.",
                openapi_example(
                    "WishlistNotFound",
                    {
                        "status": 404,
                        "data": None,
                        "message": "The requested resource was not found.",
                        "errors": {
                            "detail": "Wishlist item not found."
                        },
                    },
                    "Wishlist item not found response",
                    status_codes=["404"],
                ),
            ),
        },
    ),
)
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
