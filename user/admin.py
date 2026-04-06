from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import CityMaster, PincodeMaster, Role, StateMaster, User, UserAddress


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Customized admin interface for User model."""
    
    list_display = ('email', 'first_name', 'last_name', 'primary_phone_number', 'role', 'is_active', 'created_at')
    list_filter = ('role', 'is_active', 'is_staff', 'created_at')
    search_fields = ('email', 'first_name', 'last_name')
    ordering = ('-created_at',)
    readonly_fields = ('id', 'created_at', 'updated_at')
    
    fieldsets = (
        ('User Information', {
            'fields': ('id', 'email', 'first_name', 'last_name', 'primary_phone_number', 'alternate_phone_number')
        }),
        ('Permissions', {
            'fields': ('role', 'is_active', 'is_staff', 'is_superuser', 'is_deleted')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': (
                'email',
                'password1',
                'password2',
                'first_name',
                'last_name',
                'primary_phone_number',
                'alternate_phone_number',
                'role',
                'is_active',
            ),
        }),
    )


@admin.register(StateMaster)
class StateMasterAdmin(admin.ModelAdmin):
    list_display = ("name", "code")
    search_fields = ("name", "code")


@admin.register(CityMaster)
class CityMasterAdmin(admin.ModelAdmin):
    list_display = ("name", "state")
    list_filter = ("state",)
    search_fields = ("name", "state__name", "state__code")


@admin.register(PincodeMaster)
class PincodeMasterAdmin(admin.ModelAdmin):
    list_display = ("code", "city", "state_name")
    list_filter = ("city__state", "city")
    search_fields = ("code", "city__name", "city__state__name")

    @staticmethod
    def state_name(obj):
        return obj.city.state.name


@admin.register(UserAddress)
class UserAddressAdmin(admin.ModelAdmin):
    list_display = ("user", "label", "city", "pincode_code", "created_at")
    list_filter = ("state", "city", "is_deleted")
    search_fields = ("user__email", "city__name", "state__name", "pincode__code")
    readonly_fields = ("id", "created_at", "updated_at")

    @staticmethod
    def pincode_code(obj):
        return obj.pincode.code
