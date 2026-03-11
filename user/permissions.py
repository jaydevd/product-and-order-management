from rest_framework.permissions import BasePermission
from .models import Role


class IsAdmin(BasePermission):
    """
    Allows access only to admin users.
    """
    message = "Only admins can access this resource."

    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated and request.user.role == Role.ADMIN


class IsManager(BasePermission):
    """
    Allows access only to manager users.
    """
    message = "Only managers can access this resource."

    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated and request.user.role == Role.MANAGER


class IsAdminOrManager(BasePermission):
    """
    Allows access to admin or manager users.
    """
    message = "Only admins or managers can access this resource."

    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and request.user.role in [Role.ADMIN, Role.MANAGER]
        )


class IsUser(BasePermission):
    """
    Allows access only to regular user roles.
    """
    message = "Only regular users can access this resource."

    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated and request.user.role == Role.USER


class IsAdminOrManagerOrOwner(BasePermission):
    """
    Allows access to admins, managers, or the object owner/requester.
    """
    message = "Only admins, managers, or the resource owner can access this."

    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        # Allow admins and managers full access
        if request.user.role in [Role.ADMIN, Role.MANAGER]:
            return True
        # Allow users to access their own objects
        return obj.id == request.user.id
