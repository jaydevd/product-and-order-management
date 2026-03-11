from django.contrib import admin
from .models import Order, OrderItem, OrderStatus


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ['id', 'created_at']
    fields = ['product', 'quantity', 'price', 'created_at']


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'status', 'total_price', 'created_at']
    list_filter = ['status', 'created_at', 'is_deleted']
    search_fields = ['user__email', 'user__first_name', 'user__last_name']
    readonly_fields = ['id', 'created_at', 'updated_at', 'total_price']
    inlines = [OrderItemInline]
    fieldsets = (
        ('Order Information', {
            'fields': ('id', 'user', 'status')
        }),
        ('Amount', {
            'fields': ('total_price',)
        }),
        ('Status', {
            'fields': ('is_deleted',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def get_readonly_fields(self, request, obj=None):
        if obj:  # Editing an existing object
            return self.readonly_fields + ['user', 'status']
        return self.readonly_fields


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ['id', 'order', 'product', 'quantity', 'price', 'created_at']
    list_filter = ['created_at', 'order__status']
    search_fields = ['order__id', 'product__name']
    readonly_fields = ['id', 'created_at', 'price']
    fieldsets = (
        ('Item Information', {
            'fields': ('id', 'order', 'product')
        }),
        ('Details', {
            'fields': ('quantity', 'price')
        }),
        ('Timestamp', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )

