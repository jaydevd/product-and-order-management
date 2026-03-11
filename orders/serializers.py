from django.db import transaction
from rest_framework import serializers

from orders.models import Order, OrderItem, OrderStatus
from products.models import Product
from products.serializers import ProductCategorySerializer


class OrderItemCreateSerializer(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.select_related("category").all())
    quantity = serializers.IntegerField(min_value=1)


class OrderItemProductSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    category = ProductCategorySerializer(read_only=True)

    class Meta:
        model = Product
        fields = ("id", "name", "description", "price", "category", "is_available")
        read_only_fields = fields


class OrderItemReadSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    product = OrderItemProductSerializer(read_only=True)

    class Meta:
        model = OrderItem
        fields = ("id", "product", "quantity", "price", "created_at", "updated_at")
        read_only_fields = fields


class OrderListSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    user_id = serializers.UUIDField(source="user.id", format="hex_verbose", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    item_count = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = (
            "id",
            "user_id",
            "user_email",
            "status",
            "status_display",
            "item_count",
            "total_price",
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
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    items = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = (
            "id",
            "user_id",
            "user_email",
            "status",
            "status_display",
            "items",
            "total_price",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_items(self, obj):
        items = obj.items.filter(is_deleted=False)
        serializer = OrderItemReadSerializer(items, many=True)
        return serializer.data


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
            if not product.is_available:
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
            order = Order.objects.create(user=user, status=OrderStatus.PENDING, total_price=0)
            total_price = 0

            for item in items:
                product = Product.objects.select_for_update().get(id=item["product"].id)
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
                )
                total_price += product.price * quantity

            order.total_price = total_price
            order.save(update_fields=["total_price", "updated_at"])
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
            OrderStatus.PENDING: {OrderStatus.CONFIRMED, OrderStatus.CANCELLED},
            OrderStatus.CONFIRMED: {OrderStatus.SHIPPED, OrderStatus.CANCELLED},
            OrderStatus.SHIPPED: {OrderStatus.DELIVERED},
            OrderStatus.DELIVERED: set(),
            OrderStatus.CANCELLED: set(),
        }
        return next_status in transitions.get(current_status, set())
