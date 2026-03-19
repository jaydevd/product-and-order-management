from decimal import Decimal

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from products.models import Product
from products.serializers import ProductCategorySummarySerializer
from shopping.models import CartItem, WishlistItem


class ShoppingProductSerializer(serializers.ModelSerializer):
    """Serialize the product fields needed by cart and wishlist responses."""

    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    unit_price = serializers.DecimalField(source="price", max_digits=10, decimal_places=2, read_only=True)
    category = ProductCategorySummarySerializer(read_only=True)

    class Meta:
        model = Product
        fields = ("id", "name", "description", "unit_price", "category")
        read_only_fields = fields


class CartItemWriteSerializer(serializers.Serializer):
    """Validate product and quantity input for cart mutations."""

    product_id = serializers.PrimaryKeyRelatedField(source="product", queryset=Product.objects.select_related("category").all())
    quantity = serializers.IntegerField(min_value=1)

    def validate(self, attrs):
        """Ensure the selected product is purchasable and has enough stock."""
        product = attrs["product"]
        quantity = attrs["quantity"]
        if product.is_deleted or not product.is_available:
            raise serializers.ValidationError({"product_id": "Product is not available."})
        if product.stock < quantity:
            raise serializers.ValidationError({"quantity": f"Only {product.stock} item(s) available in stock."})
        return attrs


class CartItemReadSerializer(serializers.ModelSerializer):
    """Serialize a cart line item together with embedded product data."""

    id = serializers.IntegerField(read_only=True)
    product = ShoppingProductSerializer(read_only=True)
    line_total = serializers.SerializerMethodField()

    class Meta:
        model = CartItem
        fields = ("id", "product", "quantity", "line_total", "created_at", "updated_at")
        read_only_fields = fields

    @extend_schema_field(serializers.DecimalField(max_digits=12, decimal_places=2))
    def get_line_total(self, obj):
        """Return the computed subtotal for this cart row."""
        return obj.product.price * obj.quantity


class CartListSerializer(serializers.Serializer):
    """Serialize a full cart payload containing line items and a total amount."""

    items = serializers.SerializerMethodField()
    total_amount = serializers.SerializerMethodField()

    def get_items(self, obj):
        """Serialize each cart item included in the list payload."""
        return CartItemReadSerializer(obj, many=True).data

    def get_total_amount(self, obj):
        """Compute the total amount for the current collection of cart items."""
        total = Decimal("0.00")
        for item in obj:
            total += item.product.price * item.quantity
        return total


class WishlistItemWriteSerializer(serializers.Serializer):
    """Validate input for wishlist add and restore operations."""

    product_id = serializers.PrimaryKeyRelatedField(source="product", queryset=Product.objects.select_related("category").all())

    def validate_product(self, product):
        """Reject deleted products so unavailable items cannot be wishlisted."""
        if product.is_deleted:
            raise serializers.ValidationError("Product is not available.")
        return product


class WishlistItemReadSerializer(serializers.ModelSerializer):
    """Serialize a wishlist entry and the embedded product summary."""

    id = serializers.IntegerField(read_only=True)
    product = ShoppingProductSerializer(read_only=True)

    class Meta:
        model = WishlistItem
        fields = ("id", "product", "created_at", "updated_at")
        read_only_fields = fields
