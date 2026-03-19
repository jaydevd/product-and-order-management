import logging

from django.core.cache import cache
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.permissions import IsAuthenticated

from common.responses import success_response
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


@extend_schema_view(
    list=extend_schema(tags=["Products"]),
    retrieve=extend_schema(tags=["Products"]),
    create=extend_schema(tags=["Products"]),
    update=extend_schema(tags=["Products"]),
    partial_update=extend_schema(tags=["Products"]),
    destroy=extend_schema(tags=["Products"]),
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
    list=extend_schema(tags=["Products"]),
    retrieve=extend_schema(tags=["Products"]),
    create=extend_schema(tags=["Products"]),
    update=extend_schema(tags=["Products"]),
    partial_update=extend_schema(tags=["Products"]),
    destroy=extend_schema(tags=["Products"]),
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
        try:
            cache_key = make_product_list_cache_key(request.query_params.urlencode(), self.get_product_audience())
            cached_payload = cache.get(cache_key)
            if cached_payload is not None:
                return success_response("Products retrieved successfully.", data=cached_payload)

            queryset = self.filter_queryset(self.get_queryset())
            page = self.paginate_queryset(queryset)
            serializer = self.get_serializer(page, many=True)
            payload = self.paginator.get_paginated_payload(serializer.data)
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
        try:
            product = self.get_object()
            cache_key = make_product_detail_cache_key(product.id, self.get_product_audience())
            cached_payload = cache.get(cache_key)
            if cached_payload is not None:
                return success_response("Product retrieved successfully.", data=cached_payload)

            serializer = self.get_serializer(product)
            cache.set(cache_key, serializer.data, 600)
            return success_response("Product retrieved successfully.", data=serializer.data)
        except Exception:
            logger.exception(
                "Product detail retrieval failed.",
                extra={"api": "retrieve_product", "product_id": str(product.id), "cache_key": cache_key},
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
