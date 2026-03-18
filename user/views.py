from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.generics import CreateAPIView, GenericAPIView, RetrieveUpdateAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from common.responses import success_response
from common.views import ResponseEnvelopeMixin
from user.models import User
from user.permissions import IsAdmin
from user.serializers import (
    AdminUserUpdateSerializer,
    ChangePasswordSerializer,
    CustomTokenObtainPairSerializer,
    CustomTokenRefreshSerializer,
    ForgotPasswordSerializer,
    LogoutSerializer,
    ProfileSerializer,
    RegisterSerializer,
    ResetPasswordSerializer,
    UserSummarySerializer,
)


@extend_schema(
    tags=["Authentication"],
    responses={201: OpenApiResponse(response=RegisterSerializer)},
)
class RegisterView(ResponseEnvelopeMixin, CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    create_message = "User registered successfully."

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        response_serializer = UserSummarySerializer(user)
        return self.success(
            data=response_serializer.data,
            message=self.create_message,
            status_code=status.HTTP_201_CREATED,
        )


@extend_schema(
    tags=["Authentication"],
    responses={200: OpenApiResponse(description="JWT tokens issued successfully.")},
)
class LoginView(TokenObtainPairView):
    permission_classes = [AllowAny]
    serializer_class = CustomTokenObtainPairSerializer

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        return success_response(
            "Login successful.",
            data=response.data,
            status_code=response.status_code,
        )


@extend_schema(tags=["Authentication"])
class CustomTokenRefreshView(TokenRefreshView):
    permission_classes = [AllowAny]
    serializer_class = CustomTokenRefreshSerializer

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        return success_response(
            "Token refreshed successfully.",
            data=response.data,
            status_code=response.status_code,
        )


@extend_schema(tags=["Authentication"])
class LogoutView(ResponseEnvelopeMixin, GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = LogoutSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(message="Logout successful.", data=None, status_code=status.HTTP_200_OK)


@extend_schema_view(
    get=extend_schema(tags=["Users"]),
    patch=extend_schema(tags=["Users"]),
    put=extend_schema(tags=["Users"], exclude=True)
)
class ProfileView(ResponseEnvelopeMixin, RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ProfileSerializer
    retrieve_message = "Profile retrieved successfully."
    update_message = "Profile updated successfully."

    def get_object(self):
        return self.request.user

    def retrieve(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object())
        return self.success(data=serializer.data, message=self.retrieve_message)

    def partial_update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=serializer.data, message=self.update_message)

    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=serializer.data, message=self.update_message)


@extend_schema(tags=["Authentication"])
class ChangePasswordView(ResponseEnvelopeMixin, GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ChangePasswordSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=None, message="Password changed successfully.")


@extend_schema(tags=["Authentication"])
class ForgotPasswordView(ResponseEnvelopeMixin, GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = ForgotPasswordSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(
            data=None,
            message="If an account exists for this email, a password reset link has been sent.",
        )


@extend_schema(tags=["Authentication"])
class ResetPasswordView(ResponseEnvelopeMixin, GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = ResetPasswordSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=None, message="Password reset successfully.")


@extend_schema_view(
    list=extend_schema(tags=["Users"]),
    retrieve=extend_schema(tags=["Users"]),
    partial_update=extend_schema(tags=["Users"]),
    destroy=extend_schema(tags=["Users"]),
)
class UserViewSet(
    ResponseEnvelopeMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsAuthenticated, IsAdmin]
    serializer_class = AdminUserUpdateSerializer
    lookup_field = "id"
    lookup_url_kwarg = "user_id"
    list_message = "Users retrieved successfully."
    retrieve_message = "User retrieved successfully."
    update_message = "User updated successfully."
    delete_message = "User deleted successfully."

    def get_queryset(self):
        queryset = User.objects.all().order_by("-created_at")
        role = self.request.query_params.get("role")
        is_active = self.request.query_params.get("is_active")
        search = self.request.query_params.get("search")

        if role:
            queryset = queryset.filter(role=role)
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active.lower() == "true")
        if search:
            queryset = queryset.filter(email__icontains=search)
        return queryset

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page, many=True)
        return self.paginated_response(self.paginator, serializer.data, self.list_message)

    def retrieve(self, request, *args, **kwargs):
        user = get_object_or_404(User.objects.all(), id=kwargs["user_id"])
        serializer = self.get_serializer(user)
        return self.success(data=serializer.data, message=self.retrieve_message)

    def partial_update(self, request, *args, **kwargs):
        user = get_object_or_404(User.objects.all(), id=kwargs["user_id"])
        serializer = self.get_serializer(user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=serializer.data, message=self.update_message)

    def destroy(self, request, *args, **kwargs):
        user = get_object_or_404(User.objects.all(), id=kwargs["user_id"])
        user.is_active = False
        user.soft_delete()
        return self.success(data=None, message=self.delete_message)
