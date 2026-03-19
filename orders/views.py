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
from common.views import ResponseEnvelopeMixin
from orders.emailing import send_order_status_email
from orders.filters import OrderFilter
from orders.models import Order, OrderItem, OrderStatus
from orders.serializers import (
    OrderCreateSerializer,
    OrderDetailSerializer,
    OrderListSerializer,
    OrderStatusUpdateSerializer,
)
from products.permissions import IsAdminOrManager
from user.models import Role


logger = logging.getLogger(__name__)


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
    list=extend_schema(tags=["Orders"]),
    retrieve=extend_schema(tags=["Orders"]),
    create=extend_schema(tags=["Orders"]),
    destroy=extend_schema(tags=["Orders"]),
    update=extend_schema(exclude=True),
    partial_update=extend_schema(tags=["Orders"]),
    status=extend_schema(tags=["Orders"]),
    cancel=extend_schema(tags=["Orders"]),
)
class OrderViewSet(ResponseEnvelopeMixin, viewsets.ModelViewSet):
    """Manage order creation, retrieval, lifecycle updates, and cancellations."""

    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, OrderSearchFilter, OrderingFilter]
    filterset_class = OrderFilter
    ordering_fields = ("created_at", "updated_at", "total_amount", "status")
    ordering = ("-created_at",)

    def get_queryset(self):
        """Return role-aware order data with active items prefetched for responses."""
        item_queryset = OrderItem.objects.filter(is_deleted=False).order_by("-created_at")
        queryset = (
            Order.objects.select_related("user")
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
