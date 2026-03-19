from rest_framework import serializers

from products.models import Product, ProductCategory
from user.models import Role


class ProductCategorySerializer(serializers.ModelSerializer):
    """Serialize product category data for category management endpoints."""

    id = serializers.UUIDField(format="hex_verbose", read_only=True)

    class Meta:
        model = ProductCategory
        fields = ("id", "name", "description", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")


class ProductWriteSerializer(serializers.ModelSerializer):
    """Validate product data used by product create and update APIs."""

    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    category = serializers.PrimaryKeyRelatedField(queryset=ProductCategory.objects.all())

    class Meta:
        model = Product
        fields = (
            "id",
            "name",
            "description",
            "price",
            "category",
            "stock",
            "is_available",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_price(self, value):
        """Reject non-positive prices before saving the product."""
        if value <= 0:
            raise serializers.ValidationError("Price must be greater than zero.")
        return value

    def validate_stock(self, value):
        """Reject negative stock values for inventory integrity."""
        if value < 0:
            raise serializers.ValidationError("Stock cannot be negative.")
        return value

    def validate(self, attrs):
        """Normalize product availability based on the incoming stock value."""
        instance = getattr(self, "instance", None)
        stock_provided = "stock" in attrs
        stock = attrs.get("stock", getattr(instance, "stock", 0))

        if stock == 0:
            attrs["is_available"] = False
        elif "is_available" not in attrs and (instance is None or stock_provided):
            attrs["is_available"] = True

        return attrs


class ProductCategorySummarySerializer(serializers.ModelSerializer):
    """Serialize the minimal category shape embedded in product responses."""

    id = serializers.UUIDField(format="hex_verbose", read_only=True)

    class Meta:
        model = ProductCategory
        fields = ("id", "name")
        read_only_fields = fields


class ProductReadSerializer(serializers.ModelSerializer):
    """Serialize product details, hiding stock from regular user responses."""

    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    category = ProductCategorySummarySerializer(read_only=True)

    class Meta:
        model = Product
        fields = (
            "id",
            "name",
            "description",
            "price",
            "category",
            "stock",
            "is_available",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def to_representation(self, instance):
        """Hide inventory counts from end users while keeping staff responses complete."""
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request and getattr(request.user, "role", None) == Role.USER:
            data.pop("stock", None)
        return data
