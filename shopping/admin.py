from django.contrib import admin

from shopping.models import CartItem, WishlistItem


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "product", "quantity", "created_at"]
    search_fields = ["user__email", "product__name"]
    list_filter = ["created_at", "is_deleted"]


@admin.register(WishlistItem)
class WishlistItemAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "product", "created_at"]
    search_fields = ["user__email", "product__name"]
    list_filter = ["created_at", "is_deleted"]

