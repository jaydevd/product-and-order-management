import logging
import uuid

from django.db.models import Count, Prefetch, Q
from drf_spectacular.utils import extend_schema, extend_schema_view
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAuthenticated

from common.models import get_unix_timestamp
from common.responses import error_response, success_response
from common.swagger import (
    build_error_envelope_serializer,
    build_paginated_success_envelope_serializer,
    build_success_envelope_serializer,
    openapi_example,
    response_with_examples,
)
from common.views import ResponseEnvelopeMixin
from orders.emailing import send_order_status_email
from orders.filters import OrderFilter
from orders.models import Order, OrderItem, OrderStatus
from payments.models import PaymentMethod, PaymentOrderStatus
from payments.services import RefundService
from orders.serializers import (
    OrderCreateSerializer,
    OrderDetailSerializer,
    OrderListSerializer,
    OrderStatusUpdateSerializer,
)
from products.permissions import IsAdminOrManager
from user.models import Role


logger = logging.getLogger(__name__)


order_list_response_serializer = build_paginated_success_envelope_serializer(
    name="OrderListResponseEnvelope",
    item_serializer=OrderListSerializer(many=True),
)
order_detail_response_serializer = build_success_envelope_serializer(
    name="OrderDetailResponseEnvelope",
    data_serializer=OrderDetailSerializer,
)
null_success_response_serializer = build_success_envelope_serializer(
    name="OrderNullSuccessResponseEnvelope",
)
validation_error_response_serializer = build_error_envelope_serializer("OrderValidationErrorResponseEnvelope")
auth_error_response_serializer = build_error_envelope_serializer("OrderAuthenticationErrorResponseEnvelope")
permission_error_response_serializer = build_error_envelope_serializer("OrderPermissionErrorResponseEnvelope")
not_found_error_response_serializer = build_error_envelope_serializer("OrderNotFoundErrorResponseEnvelope")
business_error_response_serializer = build_error_envelope_serializer("OrderBusinessErrorResponseEnvelope")

order_list_item_example = {
    "id": "d5e4ea02-e08e-49b6-b19e-bf28ec1cf05d",
    "user_id": "f23c6db1-1d72-4a1d-bdd0-270d8c5d6fd6",
    "user_email": "user@example.com",
    "status": "pending",
    "item_count": 2,
    "total_amount": "599.98",
    "created_at": 1773400000,
    "updated_at": 1773400000,
}

order_detail_example = {
    "id": "d5e4ea02-e08e-49b6-b19e-bf28ec1cf05d",
    "user_id": "f23c6db1-1d72-4a1d-bdd0-270d8c5d6fd6",
    "user_email": "user@example.com",
    "status": "pending",
    "items": [
        {
            "id": "613a9e96-8330-4d83-8dcc-d1ab3d6ef70b",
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
            "quantity": 1,
            "price": "399.99",
            "created_at": 1773400000,
            "updated_at": 1773400000,
        }
    ],
    "timeline": [
        {
            "status": "pending",
            "timestamp": 1773400000,
        }
    ],
    "total_amount": "399.99",
    "created_at": 1773400000,
    "updated_at": 1773400000,
}

validation_error_example = openapi_example(
    "OrderValidationError",
    {
        "status": 400,
        "data": None,
        "message": "Validation error. Please check your input.",
        "errors": {
            "items": ["At least one order item is required."],
        },
    },
    "Validation error response",
    status_codes=["400"],
)
auth_error_example = openapi_example(
    "OrderAuthenticationError",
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
    "OrderPermissionError",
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
    "OrderNotFoundError",
    {
        "status": 404,
        "data": None,
        "message": "The requested resource was not found.",
        "errors": {
            "detail": "No Order matches the given query."
        },
    },
    "Not found response",
    status_codes=["404"],
)
business_error_example = openapi_example(
    "OrderBusinessRuleError",
    {
        "status": 400,
        "data": None,
        "message": "Use the dedicated order status endpoint to update an order.",
        "errors": {},
    },
    "Business-rule error response",
    status_codes=["400"],
)


class OrderSearchFilter(SearchFilter):
    """Search orders by customer fields, snapshot item text, and exact UUID when applicable."""

    def get_search_fields(self, view, request):
        search_term = request.query_params.get(self.search_param, "")
        search_fields = [
            "user__email",
            "user__first_name",
            "user__last_name",
            "items__product_name",
            "items__product_description",
            "items__product_category_name",
        ]

        try:
            uuid.UUID(search_term)
        except (TypeError, ValueError, AttributeError):
            return search_fields
        return ["=id", *search_fields]


@extend_schema_view(
    list=extend_schema(
        tags=["Orders"],
        responses={
            200: response_with_examples(
                order_list_response_serializer,
                "Paginated order list response.",
                openapi_example(
                    "OrderListSuccess",
                    {
                        "status": 200,
                        "message": "Orders retrieved successfully.",
                        "data": {
                            "items": [order_list_item_example],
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
                    "Order list success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
        },
    ),
    retrieve=extend_schema(
        tags=["Orders"],
        responses={
            200: response_with_examples(
                order_detail_response_serializer,
                "Order detail response.",
                openapi_example(
                    "OrderDetailSuccess",
                    {
                        "status": 200,
                        "message": "Order retrieved successfully.",
                        "data": order_detail_example,
                    },
                    "Order detail success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            404: response_with_examples(not_found_error_response_serializer, "Not found response.", not_found_error_example),
        },
    ),
    create=extend_schema(
        tags=["Orders"],
        responses={
            201: response_with_examples(
                order_detail_response_serializer,
                "Order create response.",
                openapi_example(
                    "OrderCreateSuccess",
                    {
                        "status": 201,
                        "message": "Order created successfully.",
                        "data": order_detail_example,
                    },
                    "Order create success response",
                    status_codes=["201"],
                ),
            ),
            400: response_with_examples(
                validation_error_response_serializer,
                "Validation error response.",
                validation_error_example,
                openapi_example(
                    "OrderStockError",
                    {
                        "status": 400,
                        "data": None,
                        "message": "Validation error. Please check your input.",
                        "errors": {
                            "non_field_errors": ["Insufficient stock for '4K Monitor'. Available: 0, requested: 2."],
                        },
                    },
                    "Order creation stock validation error",
                    status_codes=["400"],
                ),
            ),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
        },
    ),
    destroy=extend_schema(
        tags=["Orders"],
        responses={
            200: response_with_examples(
                null_success_response_serializer,
                "Order delete response.",
                openapi_example(
                    "OrderDeleteSuccess",
                    {
                        "status": 200,
                        "message": "Order deleted successfully.",
                        "data": None,
                    },
                    "Order delete success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            403: response_with_examples(
                business_error_response_serializer,
                "Admin-only delete error response.",
                openapi_example(
                    "OrderDeleteForbidden",
                    {
                        "status": 403,
                        "data": None,
                        "message": "Only admins can delete orders.",
                        "errors": {},
                    },
                    "Delete forbidden business-rule response",
                    status_codes=["403"],
                ),
            ),
            404: response_with_examples(not_found_error_response_serializer, "Not found response.", not_found_error_example),
        },
    ),
    update=extend_schema(exclude=True),
    partial_update=extend_schema(
        tags=["Orders"],
        responses={
            400: response_with_examples(
                business_error_response_serializer,
                "Generic order update is not supported.",
                business_error_example,
            ),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
        },
    ),
    status=extend_schema(
        tags=["Orders"],
        responses={
            201: response_with_examples(
                order_detail_response_serializer,
                "Order status update response.",
                openapi_example(
                    "OrderStatusSuccess",
                    {
                        "status": 201,
                        "message": "Order status updated successfully.",
                        "data": {
                            **order_detail_example,
                            "status": "confirmed",
                            "timeline": [
                                {
                                    "status": "pending",
                                    "timestamp": 1773400000,
                                },
                                {
                                    "status": "confirmed",
                                    "timestamp": 1773400600,
                                },
                            ],
                            "updated_at": 1773400600,
                        },
                    },
                    "Order status success response",
                    status_codes=["201"],
                ),
            ),
            400: response_with_examples(
                validation_error_response_serializer,
                "Status transition validation response.",
                openapi_example(
                    "OrderStatusTransitionError",
                    {
                        "status": 400,
                        "data": None,
                        "message": "Validation error. Please check your input.",
                        "errors": {
                            "status": ["Cannot transition order from Pending to Delivered."],
                        },
                    },
                    "Invalid status transition response",
                    status_codes=["400"],
                ),
            ),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            403: response_with_examples(permission_error_response_serializer, "Permission error.", permission_error_example),
            404: response_with_examples(not_found_error_response_serializer, "Not found response.", not_found_error_example),
        },
    ),
    cancel=extend_schema(
        tags=["Orders"],
        responses={
            200: response_with_examples(
                order_detail_response_serializer,
                "Order cancel response.",
                openapi_example(
                    "OrderCancelSuccess",
                    {
                        "status": 200,
                        "message": "Order cancelled successfully.",
                        "data": {
                            **order_detail_example,
                            "status": "cancelled",
                            "timeline": [
                                {
                                    "status": "pending",
                                    "timestamp": 1773400000,
                                },
                                {
                                    "status": "cancelled",
                                    "timestamp": 1773400700,
                                },
                            ],
                            "updated_at": 1773400700,
                        },
                    },
                    "Order cancellation success response",
                    status_codes=["200"],
                ),
            ),
            400: response_with_examples(
                business_error_response_serializer,
                "Order cancellation business-rule response.",
                openapi_example(
                    "OrderCancelNotAllowed",
                    {
                        "status": 400,
                        "data": None,
                        "message": "You cannot cancel this order.",
                        "errors": {},
                    },
                    "Cancellation rejected for owner due to order status",
                    status_codes=["400"],
                ),
            ),
            401: response_with_examples(auth_error_response_serializer, "Authentication error.", auth_error_example),
            403: response_with_examples(
                business_error_response_serializer,
                "Cancellation forbidden response.",
                openapi_example(
                    "OrderCancelForbidden",
                    {
                        "status": 403,
                        "data": None,
                        "message": "You cannot cancel this order.",
                        "errors": {},
                    },
                    "Cancellation forbidden for non-owner",
                    status_codes=["403"],
                ),
            ),
            404: response_with_examples(not_found_error_response_serializer, "Not found response.", not_found_error_example),
        },
    ),
)
class OrderViewSet(ResponseEnvelopeMixin, viewsets.ModelViewSet):
    """Manage order creation, retrieval, lifecycle updates, and cancellations."""

    queryset = Order.objects.none()
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, OrderSearchFilter, OrderingFilter]
    filterset_class = OrderFilter
    ordering_fields = ("created_at", "updated_at", "total_amount", "status")
    ordering = ("-created_at",)

    def get_queryset(self):
        """Return role-aware order data with active items prefetched for responses."""
        if getattr(self, "swagger_fake_view", False):
            return Order.objects.none()

        item_queryset = OrderItem.objects.filter(is_deleted=False).order_by("-created_at")
        queryset = (
            Order.objects.select_related("user", "payment_order")
            .prefetch_related(Prefetch("items", queryset=item_queryset, to_attr="prefetched_active_items"))
            .annotate(active_item_count=Count("items", filter=Q(items__is_deleted=False), distinct=True))
            .order_by("-created_at")
        )

        user = self.request.user
        if user.role in {Role.ADMIN, Role.MANAGER}:
            return queryset
        return queryset.filter(user=user)

    def get_serializer_class(self):
        """Choose the serializer that matches the current order action."""
        if self.action == "create":
            return OrderCreateSerializer
        if self.action == "list":
            return OrderListSerializer
        if self.action == "status":
            return OrderStatusUpdateSerializer
        return OrderDetailSerializer

    def list(self, request, *args, **kwargs):
        """Return a paginated list of orders visible to the requesting user."""
        queryset = self.filter_queryset(self.get_queryset())
        if request.query_params.get("search"):
            queryset = queryset.distinct()
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page, many=True)
        return self.paginated_response(self.paginator, serializer.data, "Orders retrieved successfully.")

    def retrieve(self, request, *args, **kwargs):
        """Return the full snapshot-based order detail for one order."""
        serializer = self.get_serializer(self.get_object(), context=self.get_serializer_context())
        return self.success(data=serializer.data, message="Order retrieved successfully.")

    def create(self, request, *args, **kwargs):
        """Create an order and return the normalized snapshot response payload."""
        serializer = self.get_serializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        order = serializer.save()
        output = OrderDetailSerializer(self.get_queryset().get(id=order.id), context=self.get_serializer_context()).data
        return success_response("Order created successfully.", data=output, status_code=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        """Prevent generic updates so status changes stay on the dedicated endpoint."""
        return error_response(
            "Use the dedicated order status endpoint to update an order.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    def partial_update(self, request, *args, **kwargs):
        """Route partial updates to the same business rule as full updates."""
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        """Soft delete an order and its items for admin-only cleanup actions."""
        if request.user.role != Role.ADMIN:
            return error_response(
                "Only admins can delete orders.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        order = self.get_object()
        order.soft_delete()
        order.items.all().soft_delete()
        return self.success(data=None, message="Order deleted successfully.")

    @action(detail=True, methods=["patch"], permission_classes=[IsAuthenticated, IsAdminOrManager], url_path="status")
    def status(self, request, pk=None):
        """Transition an order to the next allowed status and return the updated snapshot."""
        order = self.get_object()
        serializer = self.get_serializer(order, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        output = OrderDetailSerializer(self.get_queryset().get(id=order.id), context=self.get_serializer_context()).data
        return self.success(data=output, message="Order status updated successfully.", status_code=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def cancel(self, request, pk=None):
        """Cancel an order when the requesting user meets the cancellation rules."""
        order = self.get_object()

        if request.user.role == Role.ADMIN:
            allowed = order.status != OrderStatus.DELIVERED
        else:
            allowed = order.user_id == request.user.id and order.status in {OrderStatus.PENDING, OrderStatus.CONFIRMED}

        if not allowed:
            return error_response(
                "You cannot cancel this order.",
                status_code=status.HTTP_400_BAD_REQUEST if order.user_id == request.user.id else status.HTTP_403_FORBIDDEN,
            )

        try:
            for item in order.items.filter(is_deleted=False):
                # Fallback to the historical product lookup so stock can still be restored
                # even when the current relation has been soft-deleted.
                product = item.product or self._get_product_for_refund(item.product_id)
                if not product:
                    continue
                product.stock += item.quantity
                product.is_available = True
                product.save(update_fields=["stock", "is_available", "updated_at"])

            payment_order = getattr(order, "payment_order", None)
            if (
                payment_order
                and payment_order.payment_method == PaymentMethod.RAZORPAY
                and payment_order.status in {PaymentOrderStatus.CAPTURED, PaymentOrderStatus.PARTIALLY_REFUNDED}
            ):
                RefundService().refund_order(order, "order_cancelled", actor=request.user)
                payment_order.refresh_from_db()
            elif payment_order:
                payment_order.status = PaymentOrderStatus.CANCELLED
                payment_order.save(update_fields=["status", "updated_at"])

            order.status = OrderStatus.CANCELLED
            timeline = list(order.status_timeline or [])
            timeline.append({"status": OrderStatus.CANCELLED, "timestamp": get_unix_timestamp()})
            order.status_timeline = timeline
            order.save(update_fields=["status", "status_timeline", "updated_at"])
            send_order_status_email(order)
        except Exception:
            logger.exception(
                "Order cancellation failed.",
                extra={"api": "cancel_order", "order_id": str(order.id), "user_id": str(request.user.id)},
            )
            raise
        output = OrderDetailSerializer(self.get_queryset().get(id=order.id), context=self.get_serializer_context()).data
        return self.success(data=output, message="Order cancelled successfully.")

    @staticmethod
    def _get_product_for_refund(product_id):
        """Look up deleted products so refunds can still restore inventory."""
        from products.models import Product

        return Product.all_objects.filter(id=product_id).first()
