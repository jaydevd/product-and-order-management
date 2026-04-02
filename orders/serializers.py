import logging
from decimal import Decimal

from django.db import transaction
from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.utils import extend_schema_field, inline_serializer
from rest_framework import serializers

from common.models import get_unix_timestamp
from orders.emailing import send_order_status_email
from orders.models import Order, OrderItem, OrderStatus
from products.models import Product
from user.models import Role, UserAddress
from user.serializers import OrderAddressSeedSerializer, UserAddressReadSerializer
from user.validators import INDIA_COUNTRY_CODE, phone_number_validator


logger = logging.getLogger(__name__)


class OrderItemCreateSerializer(serializers.Serializer):
    """Validate a single order item request made during order creation."""

    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.select_related("category").all())
    quantity = serializers.IntegerField(min_value=1)


class OrderItemSnapshotCategorySerializer(serializers.Serializer):
    """Serialize the category snapshot stored on an order item."""

    id = serializers.UUIDField(format="hex_verbose", allow_null=True)
    name = serializers.CharField()


class OrderItemSnapshotProductSerializer(serializers.Serializer):
    """Serialize the product snapshot returned for each historical order item."""

    id = serializers.UUIDField(format="hex_verbose", allow_null=True)
    name = serializers.CharField()
    description = serializers.CharField()
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    category = OrderItemSnapshotCategorySerializer()


class OrderItemReadSerializer(serializers.ModelSerializer):
    """Render an order item using stored product snapshot fields."""

    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    product = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = ("id", "product", "quantity", "price", "created_at", "updated_at")
        read_only_fields = fields

    @extend_schema_field(OrderItemSnapshotProductSerializer)
    def get_product(self, obj):
        """Return the denormalized product snapshot captured at checkout time."""
        return {
            "id": str(obj.product_id) if obj.product_id else None,
            "name": obj.product_name,
            "description": obj.product_description,
            "unit_price": obj.product_unit_price,
            "category": {
                "id": str(obj.product_category_id) if obj.product_category_id else None,
                "name": obj.product_category_name,
            },
        }


class OrderListSerializer(serializers.ModelSerializer):
    """Serialize the compact order representation used by list responses."""

    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    user_id = serializers.UUIDField(source="user.id", format="hex_verbose", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    item_count = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = (
            "id",
            "user_id",
            "user_email",
            "status",
            "item_count",
            "total_amount",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    @extend_schema_field(serializers.IntegerField())
    def get_item_count(self, obj):
        """Return the active item count, using annotations when they are available."""
        if hasattr(obj, "active_item_count"):
            return obj.active_item_count
        return obj.items.filter(is_deleted=False).count()


class OrderDetailSerializer(serializers.ModelSerializer):
    """Serialize the full order detail response with items and timeline."""

    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    user_id = serializers.UUIDField(source="user.id", format="hex_verbose", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    items = serializers.SerializerMethodField()
    timeline = serializers.SerializerMethodField()
    delivery_address = serializers.JSONField(read_only=True)

    class Meta:
        model = Order
        fields = (
            "id",
            "user_id",
            "user_email",
            "contact_phone_number",
            "delivery_address",
            "status",
            "items",
            "timeline",
            "total_amount",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    @extend_schema_field(OrderItemReadSerializer(many=True))
    def get_items(self, obj):
        """Return active order items, preferring prefetch data when present."""
        items = getattr(obj, "prefetched_active_items", None)
        if items is None:
            items = obj.items.filter(is_deleted=False).order_by("-created_at")
        return OrderItemReadSerializer(items, many=True).data

    @extend_schema_field(
        inline_serializer(
            name="OrderTimelineEntry",
            fields={
                "status": serializers.CharField(),
                "timestamp": serializers.IntegerField(),
            },
            many=True,
        )
    )
    def get_timeline(self, obj):
        """Hide delivered timeline entries from end users until delivery is complete."""
        request = self.context.get("request")
        if not request:
            return obj.status_timeline

        role = getattr(request.user, "role", None)
        if obj.status == OrderStatus.DELIVERED and role not in {Role.ADMIN, Role.MANAGER}:
            return []
        return obj.status_timeline


class OrderCreateSerializer(serializers.Serializer):
    """Validate checkout payloads and create orders with immutable item snapshots."""

    items = OrderItemCreateSerializer(many=True)
    phone_type = serializers.ChoiceField(choices=("primary", "alternate"), required=False)
    address_id = serializers.UUIDField(required=False)
    phone_number = serializers.CharField(required=False, allow_blank=False, max_length=10)
    address = OrderAddressSeedSerializer(required=False)

    def validate_items(self, value):
        """Ensure each submitted product is unique, available, and sufficiently stocked."""
        if not value:
            raise serializers.ValidationError("At least one order item is required.")

        product_ids = [str(item["product"].id) for item in value]
        if len(product_ids) != len(set(product_ids)):
            raise serializers.ValidationError("Each product can only appear once in an order.")

        for item in value:
            product = item["product"]
            quantity = item["quantity"]
            if product.is_deleted or not product.is_available:
                raise serializers.ValidationError(f"Product '{product.name}' is not available.")
            if product.stock < quantity:
                raise serializers.ValidationError(
                    f"Insufficient stock for '{product.name}'. Available: {product.stock}, requested: {quantity}."
                )
        return value

    def validate(self, attrs):
        user = self.context["request"].user
        has_any_phone = bool(user.primary_phone_number or user.alternate_phone_number)
        has_addresses = user.addresses.filter(is_deleted=False).exists()

        phone_type = attrs.get("phone_type")
        phone_number = attrs.get("phone_number")
        address_id = attrs.get("address_id")
        address = attrs.get("address")

        if has_any_phone:
            if not phone_type:
                raise serializers.ValidationError({"phone_type": "Select a saved phone number for the order."})
            if phone_number:
                raise serializers.ValidationError(
                    {"phone_number": "Use a saved phone selection when the user already has a phone number."}
                )
            selected_phone = user.primary_phone_number if phone_type == "primary" else user.alternate_phone_number
            if not selected_phone:
                raise serializers.ValidationError({"phone_type": "The selected phone type is not available on the user profile."})
        else:
            if phone_type:
                raise serializers.ValidationError({"phone_type": "No saved phone number exists for this user yet."})
            if not phone_number:
                raise serializers.ValidationError({"phone_number": "Phone number is required to create an order."})
            try:
                phone_number_validator(phone_number)
            except DjangoValidationError as exc:
                raise serializers.ValidationError({"phone_number": list(exc.messages)})
            attrs["seed_phone_number"] = phone_number
            attrs["selected_phone_number"] = phone_number

        if has_addresses:
            if not address_id:
                raise serializers.ValidationError({"address_id": "Select a saved address for the order."})
            if address:
                raise serializers.ValidationError(
                    {"address": "Use a saved address selection when the user already has an address."}
                )
            try:
                selected_address = user.addresses.select_related("state", "city__state", "pincode__city__state").get(
                    id=address_id,
                    is_deleted=False,
                )
            except UserAddress.DoesNotExist:
                raise serializers.ValidationError({"address_id": "Selected address was not found for this user."})
            attrs["selected_address"] = selected_address
        else:
            if address_id:
                raise serializers.ValidationError({"address_id": "No saved address exists for this user yet."})
            if not address:
                raise serializers.ValidationError({"address": "Address is required to create an order."})
            attrs["seed_address_payload"] = {**address, "label": ""}

        if has_any_phone and "selected_phone_number" not in attrs:
            attrs["selected_phone_number"] = selected_phone

        return attrs

    @staticmethod
    def _serialize_address_snapshot(address):
        address_data = UserAddressReadSerializer(address).data
        address_data["country_code"] = INDIA_COUNTRY_CODE
        return address_data

    def create(self, validated_data):
        """Create an order, reserve stock, and persist item snapshot fields atomically."""
        items = validated_data["items"]
        user = self.context["request"].user
        selected_phone_number = validated_data["selected_phone_number"]

        try:
            with transaction.atomic():
                timestamp = get_unix_timestamp()
                selected_address = validated_data.get("selected_address")

                if "seed_phone_number" in validated_data and not user.primary_phone_number:
                    user.primary_phone_number = validated_data["seed_phone_number"]
                    user.save(update_fields=["primary_phone_number", "updated_at"])

                if selected_address is None and "seed_address_payload" in validated_data:
                    selected_address = UserAddress.objects.create(
                        user=user,
                        **validated_data["seed_address_payload"],
                    )

                order = Order.objects.create(
                    user=user,
                    status=OrderStatus.PENDING,
                    total_amount=Decimal("0.01"),
                    contact_phone_number=selected_phone_number,
                    delivery_address=self._serialize_address_snapshot(selected_address),
                    status_timeline=[{"status": OrderStatus.PENDING, "timestamp": timestamp}],
                )

                total_amount = Decimal("0.00")
                for item in items:
                    product = Product.objects.select_for_update().select_related("category").get(id=item["product"].id)
                    quantity = item["quantity"]
                    if product.is_deleted or not product.is_available:
                        raise serializers.ValidationError(f"Product '{product.name}' is not available.")
                    if product.stock < quantity:
                        raise serializers.ValidationError(
                            f"Insufficient stock for '{product.name}'. Available: {product.stock}, requested: {quantity}."
                        )

                    # Stock is decremented inside the transaction so checkout cannot oversell.
                    product.stock -= quantity
                    if product.stock == 0:
                        product.is_available = False
                    product.save(update_fields=["stock", "is_available", "updated_at"])

                    OrderItem.objects.create(
                        order=order,
                        product=product,
                        quantity=quantity,
                        price=product.price,
                        product_name=product.name,
                        product_description=product.description,
                        product_unit_price=product.price,
                        product_category_id=product.category_id,
                        product_category_name=product.category.name,
                    )
                    total_amount += product.price * quantity

                order.total_amount = total_amount
                order.save(update_fields=["total_amount", "updated_at"])
                return order
        except serializers.ValidationError:
            raise
        except Exception:
            logger.exception(
                "Order creation failed.",
                extra={"serializer": "OrderCreateSerializer", "user_id": str(user.id)},
            )
            raise


class OrderStatusUpdateSerializer(serializers.ModelSerializer):
    """Validate and apply supported order status transitions."""

    class Meta:
        model = Order
        fields = ("status",)

    def validate_status(self, value):
        """Reject status changes that violate the allowed transition graph."""
        order = self.instance
        if not self.is_valid_transition(order.status, value):
            raise serializers.ValidationError(
                f"Cannot transition order from {order.get_status_display()} to {OrderStatus(value).label}."
            )
        return value

    @staticmethod
    def is_valid_transition(current_status, next_status):
        """Define the allowed forward-only order status transitions."""
        transitions = {
            OrderStatus.PENDING: {OrderStatus.CONFIRMED},
            OrderStatus.CONFIRMED: {OrderStatus.SHIPPED},
            OrderStatus.SHIPPED: {OrderStatus.DELIVERED},
            OrderStatus.DELIVERED: set(),
            OrderStatus.CANCELLED: set(),
        }
        return next_status in transitions.get(current_status, set())

    def update(self, instance, validated_data):
        """Persist the new status, extend the timeline, and send notifications when needed."""
        new_status = validated_data["status"]
        try:
            if instance.status != new_status:
                timeline = list(instance.status_timeline or [])
                timeline.append({"status": new_status, "timestamp": get_unix_timestamp()})
                instance.status_timeline = timeline
            instance.status = new_status
            instance.save(update_fields=["status", "status_timeline", "updated_at"])
        except Exception:
            logger.exception(
                "Order status update failed.",
                extra={
                    "serializer": "OrderStatusUpdateSerializer",
                    "order_id": str(instance.id),
                    "new_status": new_status,
                },
            )
            raise

        if new_status in {OrderStatus.CONFIRMED, OrderStatus.DELIVERED}:
            try:
                send_order_status_email(instance)
            except Exception:
                logger.exception(
                    "Order status email delivery failed.",
                    extra={
                        "serializer": "OrderStatusUpdateSerializer",
                        "order_id": str(instance.id),
                        "new_status": new_status,
                    },
                )
        return instance
