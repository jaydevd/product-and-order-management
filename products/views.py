import logging

from django.conf import settings
from django.core.cache import cache
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import serializers, status, viewsets
from rest_framework.permissions import IsAuthenticated

from common.responses import success_response
from common.swagger import (
    build_error_envelope_serializer,
    build_paginated_success_envelope_serializer,
    build_success_envelope_serializer,
    openapi_example,
    response_with_examples,
)
from common.views import ResponseEnvelopeMixin
from products.cache_utils import invalidate_product_cache, make_product_detail_cache_key, make_product_list_cache_key
from products.filters import ProductFilter
from products.models import Product, ProductCategory
from products.permissions import IsAdmin, ProductWritePermission
from products.serializers import (
    ProductCategorySerializer,
    ProductReadSerializer,
    ProductWriteSerializer,
)
from user.models import Role


logger = logging.getLogger("products")


category_list_response_serializer = build_paginated_success_envelope_serializer(
    name="CategoryListResponseEnvelope",
    item_serializer=ProductCategorySerializer(many=True),
)
category_detail_response_serializer = build_success_envelope_serializer(
    name="CategoryDetailResponseEnvelope",
    data_serializer=ProductCategorySerializer,
)
product_list_response_serializer = build_paginated_success_envelope_serializer(
    name="ProductListResponseEnvelope",
    item_serializer=ProductReadSerializer(many=True),
)
product_detail_response_serializer = build_success_envelope_serializer(
    name="ProductDetailResponseEnvelope",
    data_serializer=ProductReadSerializer,
)
null_success_response_serializer = build_success_envelope_serializer(
    name="ProductNullSuccessResponseEnvelope",
)
validation_error_response_serializer = build_error_envelope_serializer("ProductValidationErrorResponseEnvelope")
auth_error_response_serializer = build_error_envelope_serializer("ProductAuthenticationErrorResponseEnvelope")
permission_error_response_serializer = build_error_envelope_serializer("ProductPermissionErrorResponseEnvelope")
not_found_error_response_serializer = build_error_envelope_serializer("ProductNotFoundErrorResponseEnvelope")

category_example = {
    "id": "3d2d5a9a-1111-4c11-9999-1d5f61234567",
    "name": "Electronics",
    "description": "Devices and accessories",
    "created_at": 1773300000,
    "updated_at": 1773300000,
}

product_example = {
    "id": "6bf4fd8f-9b7b-4b1f-944b-1e8d6a2eb8b8",
    "name": "4K Monitor",
    "description": "27 inch IPS display",
    "price": "399.99",
    "category": {
        "id": "3d2d5a9a-1111-4c11-9999-1d5f61234567",
        "name": "Electronics",
    },
    "stock": 10,
    "is_available": True,
    "created_at": 1773300100,
    "updated_at": 1773300100,
}

validation_error_example = openapi_example(
    "ProductValidationError",
    {
        "status": 400,
        "data": None,
        "message": "Validation error. Please check your input.",
        "errors": {
            "price": ["Price must be greater than zero."],
            "stock": ["Stock cannot be negative."],
        },
    },
    "Validation error response",
    status_codes=["400"],
)
auth_error_example = openapi_example(
    "ProductAuthenticationError",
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
permission_error_example = openapi_example(
    "ProductPermissionError",
    {
        "status": 403,
        "data": None,
        "message": "You do not have permission to perform this action.",
        "errors": {
            "detail": "You do not have permission to perform this action."
        },
    },
    "Permission error response",
    status_codes=["403"],
)
not_found_error_example = openapi_example(
    "ProductNotFoundError",
    {
        "status": 404,
        "data": None,
        "message": "The requested resource was not found.",
        "errors": {
            "detail": "No Product matches the given query."
        },
    },
    "Not found response",
    status_codes=["404"],
)


@extend_schema_view(
    list=extend_schema(
        tags=["Products"],
        responses={
            200: response_with_examples(
                category_list_response_serializer,
                "Paginated category list response.",
                openapi_example(
                    "CategoryListSuccess",
                    {
                        "status": 200,
                        "message": "Categories retrieved successfully.",
                        "data": {
                            "items": [category_example],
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
                    "Category list success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
        },
    ),
    retrieve=extend_schema(
        tags=["Products"],
        responses={
            200: response_with_examples(
                category_detail_response_serializer,
                "Category detail response.",
                openapi_example(
                    "CategoryDetailSuccess",
                    {
                        "status": 200,
                        "message": "Category retrieved successfully.",
                        "data": category_example,
                    },
                    "Category detail success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            404: response_with_examples(not_found_error_response_serializer, "Not found response.", not_found_error_example),
        },
    ),
    create=extend_schema(
        tags=["Products"],
        responses={
            201: response_with_examples(
                category_detail_response_serializer,
                "Category create response.",
                openapi_example(
                    "CategoryCreateSuccess",
                    {
                        "status": 201,
                        "message": "Category created successfully.",
                        "data": category_example,
                    },
                    "Category create success response",
                    status_codes=["201"],
                ),
            ),
            400: response_with_examples(validation_error_response_serializer, "Validation error response.", validation_error_example),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            403: response_with_examples(permission_error_response_serializer, "Permission error.", permission_error_example),
        },
    ),
    update=extend_schema(
        tags=["Products"],
        responses={
            200: response_with_examples(
                category_detail_response_serializer,
                "Category update response.",
                openapi_example(
                    "CategoryUpdateSuccess",
                    {
                        "status": 200,
                        "message": "Category updated successfully.",
                        "data": {
                            **category_example,
                            "description": "Updated category description",
                            "updated_at": 1773300200,
                        },
                    },
                    "Category update success response",
                    status_codes=["200"],
                ),
            ),
            400: response_with_examples(validation_error_response_serializer, "Validation error response.", validation_error_example),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            403: response_with_examples(permission_error_response_serializer, "Permission error.", permission_error_example),
            404: response_with_examples(not_found_error_response_serializer, "Not found response.", not_found_error_example),
        },
    ),
    partial_update=extend_schema(
        tags=["Products"],
        responses={
            200: response_with_examples(
                category_detail_response_serializer,
                "Category partial update response.",
                openapi_example(
                    "CategoryPartialUpdateSuccess",
                    {
                        "status": 200,
                        "message": "Category updated successfully.",
                        "data": {
                            **category_example,
                            "description": "Accessories and peripherals",
                            "updated_at": 1773300300,
                        },
                    },
                    "Category partial update success response",
                    status_codes=["200"],
                ),
            ),
            400: response_with_examples(validation_error_response_serializer, "Validation error response.", validation_error_example),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            403: response_with_examples(permission_error_response_serializer, "Permission error.", permission_error_example),
            404: response_with_examples(not_found_error_response_serializer, "Not found response.", not_found_error_example),
        },
    ),
    destroy=extend_schema(
        tags=["Products"],
        responses={
            200: response_with_examples(
                null_success_response_serializer,
                "Category delete response.",
                openapi_example(
                    "CategoryDeleteSuccess",
                    {
                        "status": 200,
                        "message": "Category deleted successfully.",
                        "data": None,
                    },
                    "Category delete success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            403: response_with_examples(permission_error_response_serializer, "Permission error.", permission_error_example),
            404: response_with_examples(not_found_error_response_serializer, "Not found response.", not_found_error_example),
        },
    ),
)
class ProductCategoryViewSet(ResponseEnvelopeMixin, viewsets.ModelViewSet):
    """Manage product categories used to organize the catalog."""

    queryset = ProductCategory.objects.all().order_by("-created_at")
    serializer_class = ProductCategorySerializer
    ordering_fields = ("name", "created_at", "updated_at")
    ordering = ("-created_at",)

    def get_permissions(self):
        """Apply stricter permissions to category write and delete operations."""
        if self.action == "destroy":
            return [IsAuthenticated(), IsAdmin()]
        if self.action in {"create", "update", "partial_update"}:
            return [IsAuthenticated(), ProductWritePermission()]
        return [IsAuthenticated()]

    def list(self, request, *args, **kwargs):
        """Return a paginated list of product categories."""
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page, many=True)
        return self.paginated_response(self.paginator, serializer.data, "Categories retrieved successfully.")

    def retrieve(self, request, *args, **kwargs):
        """Return the details of a single category."""
        serializer = self.get_serializer(self.get_object())
        return self.success(data=serializer.data, message="Category retrieved successfully.")

    def create(self, request, *args, **kwargs):
        """Create a product category and return the normalized payload."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(
            data=serializer.data,
            message="Category created successfully.",
            status_code=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        """Apply a partial update to a product category."""
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=serializer.data, message="Category updated successfully.")

    def update(self, request, *args, **kwargs):
        """Replace the editable fields of a product category."""
        serializer = self.get_serializer(self.get_object(), data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=serializer.data, message="Category updated successfully.")

    def destroy(self, request, *args, **kwargs):
        """Soft delete a category and invalidate cached catalog views."""
        category = self.get_object()
        try:
            category.soft_delete()
            invalidate_product_cache(scope="all")
        except Exception:
            logger.exception(
                "Category deletion failed.",
                extra={"api": "delete_category", "category_id": str(category.id)},
            )
            raise
        return self.success(data=None, message="Category deleted successfully.")


@extend_schema_view(
    list=extend_schema(
        tags=["Products"],
        responses={
            200: response_with_examples(
                product_list_response_serializer,
                "Paginated product list response.",
                openapi_example(
                    "ProductListSuccess",
                    {
                        "status": 200,
                        "message": "Products retrieved successfully.",
                        "data": {
                            "items": [product_example],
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
                    "Product list success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
        },
    ),
    retrieve=extend_schema(
        tags=["Products"],
        responses={
            200: response_with_examples(
                product_detail_response_serializer,
                "Product detail response.",
                openapi_example(
                    "ProductDetailSuccess",
                    {
                        "status": 200,
                        "message": "Product retrieved successfully.",
                        "data": product_example,
                    },
                    "Product detail success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            404: response_with_examples(not_found_error_response_serializer, "Not found response.", not_found_error_example),
        },
    ),
    create=extend_schema(
        tags=["Products"],
        responses={
            201: response_with_examples(
                product_detail_response_serializer,
                "Product create response.",
                openapi_example(
                    "ProductCreateSuccess",
                    {
                        "status": 201,
                        "message": "Product created successfully.",
                        "data": product_example,
                    },
                    "Product create success response",
                    status_codes=["201"],
                ),
            ),
            400: response_with_examples(validation_error_response_serializer, "Validation error response.", validation_error_example),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            403: response_with_examples(permission_error_response_serializer, "Permission error.", permission_error_example),
        },
    ),
    update=extend_schema(
        tags=["Products"],
        responses={
            200: response_with_examples(
                product_detail_response_serializer,
                "Product update response.",
                openapi_example(
                    "ProductUpdateSuccess",
                    {
                        "status": 200,
                        "message": "Product updated successfully.",
                        "data": {
                            **product_example,
                            "price": "429.99",
                            "updated_at": 1773300400,
                        },
                    },
                    "Product update success response",
                    status_codes=["200"],
                ),
            ),
            400: response_with_examples(validation_error_response_serializer, "Validation error response.", validation_error_example),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            403: response_with_examples(permission_error_response_serializer, "Permission error.", permission_error_example),
            404: response_with_examples(not_found_error_response_serializer, "Not found response.", not_found_error_example),
        },
    ),
    partial_update=extend_schema(
        tags=["Products"],
        responses={
            200: response_with_examples(
                product_detail_response_serializer,
                "Product partial update response.",
                openapi_example(
                    "ProductPartialUpdateSuccess",
                    {
                        "status": 200,
                        "message": "Product updated successfully.",
                        "data": {
                            **product_example,
                            "stock": 8,
                            "updated_at": 1773300500,
                        },
                    },
                    "Product partial update success response",
                    status_codes=["200"],
                ),
            ),
            400: response_with_examples(validation_error_response_serializer, "Validation error response.", validation_error_example),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            403: response_with_examples(permission_error_response_serializer, "Permission error.", permission_error_example),
            404: response_with_examples(not_found_error_response_serializer, "Not found response.", not_found_error_example),
        },
    ),
    destroy=extend_schema(
        tags=["Products"],
        responses={
            200: response_with_examples(
                null_success_response_serializer,
                "Product delete response.",
                openapi_example(
                    "ProductDeleteSuccess",
                    {
                        "status": 200,
                        "message": "Product deleted successfully.",
                        "data": None,
                    },
                    "Product delete success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            403: response_with_examples(permission_error_response_serializer, "Permission error.", permission_error_example),
            404: response_with_examples(not_found_error_response_serializer, "Not found response.", not_found_error_example),
        },
    ),
)
class ProductViewSet(ResponseEnvelopeMixin, viewsets.ModelViewSet):
    """Manage products with cache-backed read endpoints and role-aware permissions."""

    permission_classes = [IsAuthenticated, ProductWritePermission]
    filterset_class = ProductFilter
    search_fields = ("name", "description")
    ordering_fields = ("name", "price", "stock", "created_at", "updated_at")
    ordering = ("-created_at",)

    def get_queryset(self):
        """Return products with their category data ready for API serialization."""
        return Product.objects.select_related("category").order_by("-created_at")

    def get_product_audience(self):
        """Differentiate cache keys for end users versus staff audiences."""
        return "user" if getattr(self.request.user, "role", None) == Role.USER else "staff"

    def get_serializer_class(self):
        """Use write serializers for mutations and read serializers for responses."""
        if self.action in {"create", "update", "partial_update"}:
            return ProductWriteSerializer
        return ProductReadSerializer

    def list(self, request, *args, **kwargs):
        """Return a cached or freshly built paginated product catalog response."""
        cache_key = None
        try:
            if getattr(settings, "REDIS_ENABLED", True):
                cache_key = make_product_list_cache_key(request.query_params.urlencode(), self.get_product_audience())
                cached_payload = cache.get(cache_key)
                if cached_payload is not None:
                    return success_response("Products retrieved successfully.", data=cached_payload)

            queryset = self.filter_queryset(self.get_queryset())
            page = self.paginate_queryset(queryset)
            serializer = self.get_serializer(page, many=True)
            payload = self.paginator.get_paginated_payload(serializer.data)
            if getattr(settings, "REDIS_ENABLED", True):
                cache.set(cache_key, payload, 300)
            return success_response("Products retrieved successfully.", data=payload)
        except Exception:
            logger.exception(
                "Product list retrieval failed.",
                extra={"api": "list_products", "cache_key": cache_key},
            )
            raise

    def retrieve(self, request, *args, **kwargs):
        """Return one product, using the audience-specific cache when available."""
        product = None
        cache_key = None
        try:
            product = self.get_object()
            if getattr(settings, "REDIS_ENABLED", True):
                cache_key = make_product_detail_cache_key(product.id, self.get_product_audience())
                cached_payload = cache.get(cache_key)
                if cached_payload is not None:
                    return success_response("Product retrieved successfully.", data=cached_payload)

            serializer = self.get_serializer(product)
            if getattr(settings, "REDIS_ENABLED", True):
                cache.set(cache_key, serializer.data, 600)
            return success_response("Product retrieved successfully.", data=serializer.data)
        except Exception:
            logger.exception(
                "Product detail retrieval failed.",
                extra={"api": "retrieve_product", "product_id": str(product.id) if product else None, "cache_key": cache_key},
            )
            raise

    def create(self, request, *args, **kwargs):
        """Create a product and clear related product cache entries."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            product = serializer.save()
            invalidate_product_cache(scope="all")
        except Exception:
            logger.exception("Product creation failed.", extra={"api": "create_product"})
            raise
        output = ProductReadSerializer(product, context=self.get_serializer_context()).data
        return success_response("Product created successfully.", data=output, status_code=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        """Apply a partial product update and invalidate cached catalog responses."""
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            product = serializer.save()
            invalidate_product_cache(scope="all")
        except Exception:
            logger.exception(
                "Product partial update failed.",
                extra={"api": "partial_update_product", "product_id": str(serializer.instance.id)},
            )
            raise
        output = ProductReadSerializer(product, context=self.get_serializer_context()).data
        return success_response("Product updated successfully.", data=output)

    def update(self, request, *args, **kwargs):
        """Replace a product and invalidate cached catalog responses."""
        serializer = self.get_serializer(self.get_object(), data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            product = serializer.save()
            invalidate_product_cache(scope="all")
        except Exception:
            logger.exception(
                "Product update failed.",
                extra={"api": "update_product", "product_id": str(serializer.instance.id)},
            )
            raise
        output = ProductReadSerializer(product, context=self.get_serializer_context()).data
        return success_response("Product updated successfully.", data=output)

    def destroy(self, request, *args, **kwargs):
        """Soft delete a product and invalidate catalog caches."""
        product = self.get_object()
        try:
            product.soft_delete()
            invalidate_product_cache(scope="all")
        except Exception:
            logger.exception(
                "Product deletion failed.",
                extra={"api": "delete_product", "product_id": str(product.id)},
            )
            raise
        return success_response("Product deleted successfully.", data=None)
