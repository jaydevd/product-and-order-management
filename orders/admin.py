from django.contrib import admin

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = [
        "id",
        "product",
        "quantity",
        "price",
        "product_name",
        "product_category_name",
        "created_at",
        "updated_at",
    ]
    fields = [
        "product",
        "quantity",
        "price",
        "product_name",
        "product_category_name",
        "created_at",
        "updated_at",
    ]
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "contact_phone_number", "status", "total_amount", "item_count", "created_at"]
    list_filter = ["status", "created_at", "is_deleted"]
    search_fields = ["user__email", "user__first_name", "user__last_name"]
    readonly_fields = ["id", "created_at", "updated_at", "total_amount", "contact_phone_number", "delivery_address", "status_timeline"]
    inlines = [OrderItemInline]
    fieldsets = (
        ("Order Information", {"fields": ("id", "user", "status", "contact_phone_number", "delivery_address")}),
        ("Amount", {"fields": ("total_amount",)}),
        ("Timeline", {"fields": ("status_timeline",)}),
        ("Status", {"fields": ("is_deleted",)}),
        ("Timestamps", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return self.readonly_fields + ["user", "status"]
        return self.readonly_fields

    @staticmethod
    def item_count(obj):
        return obj.items.filter(is_deleted=False).count()


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ["id", "order", "product_name", "quantity", "price", "created_at"]
    search_fields = ["order__id", "product_name", "product_category_name"]
    list_filter = ["created_at", "is_deleted", "order__status"]
    readonly_fields = [
        "id",
        "created_at",
        "updated_at",
        "product_name",
        "product_description",
        "product_unit_price",
        "product_category_id",
        "product_category_name",
    ]
