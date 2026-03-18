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


@extend_schema_view(
    list=extend_schema(tags=["Products"]),
    retrieve=extend_schema(tags=["Products"]),
    create=extend_schema(tags=["Products"]),
    update=extend_schema(tags=["Products"]),
    partial_update=extend_schema(tags=["Products"]),
    destroy=extend_schema(tags=["Products"]),
)
class ProductCategoryViewSet(ResponseEnvelopeMixin, viewsets.ModelViewSet):
    queryset = ProductCategory.objects.all().order_by("-created_at")
    serializer_class = ProductCategorySerializer

    def get_permissions(self):
        if self.action == "destroy":
            return [IsAuthenticated(), IsAdmin()]
        if self.action in {"create", "update", "partial_update"}:
            return [IsAuthenticated(), ProductWritePermission()]
        return [IsAuthenticated()]

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page, many=True)
        return self.paginated_response(self.paginator, serializer.data, "Categories retrieved successfully.")

    def retrieve(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object())
        return self.success(data=serializer.data, message="Category retrieved successfully.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(
            data=serializer.data,
            message="Category created successfully.",
            status_code=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=serializer.data, message="Category updated successfully.")

    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=serializer.data, message="Category updated successfully.")

    def destroy(self, request, *args, **kwargs):
        category = self.get_object()
        category.soft_delete()
        invalidate_product_cache(scope="all")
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
    permission_classes = [IsAuthenticated, ProductWritePermission]
    filterset_class = ProductFilter
    search_fields = ("name", "description")
    ordering_fields = ("name", "price", "stock", "created_at", "updated_at")
    ordering = ("-created_at",)

    def get_queryset(self):
        return Product.objects.select_related("category").order_by("-created_at")

    def get_product_audience(self):
        return "user" if getattr(self.request.user, "role", None) == Role.USER else "staff"

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return ProductWriteSerializer
        return ProductReadSerializer

    def list(self, request, *args, **kwargs):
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

    def retrieve(self, request, *args, **kwargs):
        product = self.get_object()
        cache_key = make_product_detail_cache_key(product.id, self.get_product_audience())
        cached_payload = cache.get(cache_key)
        if cached_payload is not None:
            return success_response("Product retrieved successfully.", data=cached_payload)

        serializer = self.get_serializer(product)
        cache.set(cache_key, serializer.data, 600)
        return success_response("Product retrieved successfully.", data=serializer.data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.save()
        invalidate_product_cache(scope="all")
        output = ProductReadSerializer(product, context=self.get_serializer_context()).data
        return success_response("Product created successfully.", data=output, status_code=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        product = serializer.save()
        invalidate_product_cache(scope="all")
        output = ProductReadSerializer(product, context=self.get_serializer_context()).data
        return success_response("Product updated successfully.", data=output)

    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.save()
        invalidate_product_cache(scope="all")
        output = ProductReadSerializer(product, context=self.get_serializer_context()).data
        return success_response("Product updated successfully.", data=output)

    def destroy(self, request, *args, **kwargs):
        product = self.get_object()
        product.soft_delete()
        invalidate_product_cache(scope="all")
        return success_response("Product deleted successfully.", data=None)
