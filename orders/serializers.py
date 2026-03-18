from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from common.models import get_unix_timestamp
from orders.emailing import send_order_status_email
from orders.models import Order, OrderItem, OrderStatus
from products.models import Product
from user.models import Role


class OrderItemCreateSerializer(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.select_related("category").all())
    quantity = serializers.IntegerField(min_value=1)


class OrderItemSnapshotCategorySerializer(serializers.Serializer):
    id = serializers.UUIDField(format="hex_verbose", allow_null=True)
    name = serializers.CharField()


class OrderItemSnapshotProductSerializer(serializers.Serializer):
    id = serializers.UUIDField(format="hex_verbose", allow_null=True)
    name = serializers.CharField()
    description = serializers.CharField()
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    category = OrderItemSnapshotCategorySerializer()


class OrderItemReadSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    product = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = ("id", "product", "quantity", "price", "created_at", "updated_at")
        read_only_fields = fields

    def get_product(self, obj):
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

    def get_item_count(self, obj):
        if hasattr(obj, "active_item_count"):
            return obj.active_item_count
        return obj.items.filter(is_deleted=False).count()


class OrderDetailSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    user_id = serializers.UUIDField(source="user.id", format="hex_verbose", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    items = serializers.SerializerMethodField()
    timeline = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = (
            "id",
            "user_id",
            "user_email",
            "status",
            "items",
            "timeline",
            "total_amount",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_items(self, obj):
        items = getattr(obj, "prefetched_active_items", None)
        if items is None:
            items = obj.items.filter(is_deleted=False).order_by("-created_at")
        return OrderItemReadSerializer(items, many=True).data

    def get_timeline(self, obj):
        request = self.context.get("request")
        if not request:
            return obj.status_timeline

        role = getattr(request.user, "role", None)
        if obj.status == OrderStatus.DELIVERED and role not in {Role.ADMIN, Role.MANAGER}:
            return []
        return obj.status_timeline


class OrderCreateSerializer(serializers.Serializer):
    items = OrderItemCreateSerializer(many=True)

    def validate_items(self, value):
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

    def create(self, validated_data):
        items = validated_data["items"]
        user = self.context["request"].user

        with transaction.atomic():
            timestamp = get_unix_timestamp()
            order = Order.objects.create(
                user=user,
                status=OrderStatus.PENDING,
                total_amount=Decimal("0.01"),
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


class OrderStatusUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = ("status",)

    def validate_status(self, value):
        order = self.instance
        if not self.is_valid_transition(order.status, value):
            raise serializers.ValidationError(
                f"Cannot transition order from {order.get_status_display()} to {OrderStatus(value).label}."
            )
        return value

    @staticmethod
    def is_valid_transition(current_status, next_status):
        transitions = {
            OrderStatus.PENDING: {OrderStatus.CONFIRMED},
            OrderStatus.CONFIRMED: {OrderStatus.SHIPPED},
            OrderStatus.SHIPPED: {OrderStatus.DELIVERED},
            OrderStatus.DELIVERED: set(),
            OrderStatus.CANCELLED: set(),
        }
        return next_status in transitions.get(current_status, set())

    def update(self, instance, validated_data):
        new_status = validated_data["status"]
        if instance.status != new_status:
            timeline = list(instance.status_timeline or [])
            timeline.append({"status": new_status, "timestamp": get_unix_timestamp()})
            instance.status_timeline = timeline
        instance.status = new_status
        instance.save(update_fields=["status", "status_timeline", "updated_at"])
        if new_status in {OrderStatus.CONFIRMED, OrderStatus.DELIVERED}:
            send_order_status_email(instance)
        return instance
