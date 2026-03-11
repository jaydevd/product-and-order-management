from rest_framework.permissions import SAFE_METHODS, BasePermission

from user.models import Role


class IsAdmin(BasePermission):
    message = "Only admins can perform this action."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == Role.ADMIN)


class IsAdminOrManager(BasePermission):
    message = "Only admins or managers can perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in {Role.ADMIN, Role.MANAGER}
        )


class ProductWritePermission(BasePermission):
    message = "You do not have permission to manage products."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        if request.method == "DELETE":
            return bool(request.user and request.user.is_authenticated and request.user.role == Role.ADMIN)
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in {Role.ADMIN, Role.MANAGER}
        )
