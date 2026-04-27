from django.shortcuts import get_object_or_404
from django.db.models import Q
from drf_spectacular.utils import extend_schema, extend_schema_view, inline_serializer
from rest_framework import mixins, status, viewsets
from rest_framework.generics import CreateAPIView, GenericAPIView, RetrieveUpdateAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework import serializers
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from common.responses import success_response
from common.swagger import (
    build_error_envelope_serializer,
    build_paginated_success_envelope_serializer,
    build_success_envelope_serializer,
    openapi_example,
    response_with_examples,
)
from common.views import ResponseEnvelopeMixin
from user.models import CityMaster, PincodeMaster, StateMaster, User, UserAddress
from user.permissions import IsAdmin
from user.serializers import (
    AdminUserUpdateSerializer,
    ChangePasswordSerializer,
    CitySummarySerializer,
    CustomTokenObtainPairSerializer,
    CustomTokenRefreshSerializer,
    ForgotPasswordSerializer,
    GoogleAuthSerializer,
    LogoutSerializer,
    PincodeSummarySerializer,
    ProfileSerializer,
    RegisterSerializer,
    ResetPasswordSerializer,
    StateSummarySerializer,
    UserAddressReadSerializer,
    UserAddressWriteSerializer,
    UserSummarySerializer,
)


login_data_serializer = inline_serializer(
    name="LoginResponseData",
    fields={
        "access": serializers.CharField(),
        "refresh": serializers.CharField(),
        "user": UserSummarySerializer(),
    },
)

token_refresh_data_serializer = inline_serializer(
    name="TokenRefreshResponseData",
    fields={
        "access": serializers.CharField(),
        "refresh": serializers.CharField(),
    },
)

user_list_response_serializer = build_paginated_success_envelope_serializer(
    name="UserListResponseEnvelope",
    item_serializer=AdminUserUpdateSerializer(many=True),
)
user_detail_response_serializer = build_success_envelope_serializer(
    name="UserDetailResponseEnvelope",
    data_serializer=AdminUserUpdateSerializer,
)
profile_response_serializer = build_success_envelope_serializer(
    name="ProfileResponseEnvelope",
    data_serializer=ProfileSerializer,
)
register_response_serializer = build_success_envelope_serializer(
    name="RegisterResponseEnvelope",
    data_serializer=UserSummarySerializer,
)
login_response_serializer = build_success_envelope_serializer(
    name="LoginResponseEnvelope",
    data_serializer=login_data_serializer,
)
token_refresh_response_serializer = build_success_envelope_serializer(
    name="TokenRefreshResponseEnvelope",
    data_serializer=token_refresh_data_serializer,
)
null_success_response_serializer = build_success_envelope_serializer(
    name="NullSuccessResponseEnvelope",
)
validation_error_response_serializer = build_error_envelope_serializer("ValidationErrorResponseEnvelope")
auth_error_response_serializer = build_error_envelope_serializer("AuthenticationErrorResponseEnvelope")
permission_error_response_serializer = build_error_envelope_serializer("PermissionErrorResponseEnvelope")
not_found_error_response_serializer = build_error_envelope_serializer("NotFoundErrorResponseEnvelope")
address_list_response_serializer = build_success_envelope_serializer(
    name="AddressListResponseEnvelope",
    data_serializer=UserAddressReadSerializer(many=True),
)
address_detail_response_serializer = build_success_envelope_serializer(
    name="AddressDetailResponseEnvelope",
    data_serializer=UserAddressReadSerializer,
)
state_list_response_serializer = build_success_envelope_serializer(
    name="StateListResponseEnvelope",
    data_serializer=StateSummarySerializer(many=True),
)
city_list_response_serializer = build_success_envelope_serializer(
    name="CityListResponseEnvelope",
    data_serializer=CitySummarySerializer(many=True),
)
pincode_list_response_serializer = build_success_envelope_serializer(
    name="PincodeListResponseEnvelope",
    data_serializer=PincodeSummarySerializer(many=True),
)

user_summary_example = {
    "id": "f23c6db1-1d72-4a1d-bdd0-270d8c5d6fd6",
    "email": "user@example.com",
    "first_name": "Asha",
    "last_name": "Patel",
    "role": "user",
    "is_active": True,
    "created_at": 1773100000,
    "updated_at": 1773100000,
}

admin_user_example = {
    "id": "0a4ba3d2-8aeb-4c36-a0fc-ff6a55cbe2b1",
    "email": "manager@example.com",
    "first_name": "Riya",
    "last_name": "Shah",
    "role": "manager",
    "is_active": True,
    "created_at": 1773200000,
    "updated_at": 1773200500,
}

register_success_example = openapi_example(
    "RegisterSuccess",
    {
        "status": 201,
        "message": "User registered successfully.",
        "data": user_summary_example,
    },
    "Registration success response",
    status_codes=["201"],
)
login_success_example = openapi_example(
    "LoginSuccess",
    {
        "status": 200,
        "message": "Login successful.",
        "data": {
            "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.access",
            "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.refresh",
            "user": user_summary_example,
        },
    },
    "Login success response",
    status_codes=["200"],
)
token_refresh_success_example = openapi_example(
    "TokenRefreshSuccess",
    {
        "status": 200,
        "message": "Token refreshed successfully.",
        "data": {
            "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.new-access",
            "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.rotated-refresh",
        },
    },
    "Token refresh success response",
    status_codes=["200"],
)
null_success_example = openapi_example(
    "NullSuccess",
    {
        "status": 200,
        "message": "Operation completed successfully.",
        "data": None,
    },
    "Null-data success response",
    status_codes=["200"],
)
validation_error_example = openapi_example(
    "ValidationError",
    {
        "status": 400,
        "data": None,
        "message": "Validation error. Please check your input.",
        "errors": {
            "email": ["A user with this email already exists."],
            "password": ["This password is too common."],
        },
    },
    "Validation error response",
    status_codes=["400"],
)
auth_error_example = openapi_example(
    "AuthenticationError",
    {
        "status": 401,
        "data": None,
        "message": "Authentication credentials were not provided or are invalid.",
        "errors": {
            "detail": "Authentication credentials were not provided."
        },
    },
    "Authentication error response",
    status_codes=["401"],
)
permission_error_example = openapi_example(
    "PermissionError",
    {
        "status": 403,
        "data": None,
        "message": "You do not have permission to perform this action.",
        "errors": {
            "detail": "You do not have permission to perform this action."
        },
    },
    "Permission error response",
    status_codes=["403"],
)
not_found_error_example = openapi_example(
    "NotFoundError",
    {
        "status": 404,
        "data": None,
        "message": "The requested resource was not found.",
        "errors": {
            "detail": "No User matches the given query."
        },
    },
    "Not found response",
    status_codes=["404"],
)
user_list_success_example = openapi_example(
    "UserListSuccess",
    {
        "status": 200,
        "message": "Users retrieved successfully.",
        "data": {
            "items": [admin_user_example],
            "pagination": {
                "page": 1,
                "page_size": 10,
                "total_items": 1,
                "total_pages": 1,
                "has_next": False,
                "has_previous": False,
            },
        },
    },
    "Paginated user list response",
    status_codes=["200"],
)
profile_success_example = openapi_example(
    "ProfileSuccess",
    {
        "status": 200,
        "message": "Profile retrieved successfully.",
        "data": user_summary_example,
    },
    "Profile success response",
    status_codes=["200"],
)
user_detail_success_example = openapi_example(
    "UserDetailSuccess",
    {
        "status": 200,
        "message": "User retrieved successfully.",
        "data": admin_user_example,
    },
    "User detail success response",
    status_codes=["200"],
)


@extend_schema(
    tags=["Authentication"],
    responses={
        201: response_with_examples(
            register_response_serializer,
            "User registration response.",
            register_success_example,
        ),
        400: response_with_examples(
            validation_error_response_serializer,
            "Validation error response.",
            validation_error_example,
        ),
    },
)
class RegisterView(ResponseEnvelopeMixin, CreateAPIView):
    """Create a new user account with the public registration workflow."""

    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    create_message = "User registered successfully."

    def create(self, request, *args, **kwargs):
        """Validate registration input and return the created user summary."""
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
    responses={
        200: response_with_examples(
            login_response_serializer,
            "JWT tokens issued successfully.",
            login_success_example,
        ),
        400: response_with_examples(
            validation_error_response_serializer,
            "Validation error response.",
            validation_error_example,
        ),
    },
)
class LoginView(TokenObtainPairView):
    """Issue JWT access and refresh tokens for a valid user."""

    permission_classes = [AllowAny]
    serializer_class = CustomTokenObtainPairSerializer

    def post(self, request, *args, **kwargs):
        """Wrap the JWT token response in the project response envelope."""
        response = super().post(request, *args, **kwargs)
        return success_response(
            "Login successful.",
            data=response.data,
            status_code=response.status_code,
        )


@extend_schema(
    tags=["Authentication"],
    request=GoogleAuthSerializer,
    responses={
        200: response_with_examples(
            login_response_serializer,
            "Google login completed successfully.",
            openapi_example(
                "GoogleLoginSuccess",
                {
                    "status": 200,
                    "message": "Google login successful.",
                    "data": {
                        "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.access",
                        "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.refresh",
                        "user": user_summary_example,
                    },
                },
                "Google login success response",
                status_codes=["200"],
            ),
        ),
        400: response_with_examples(
            validation_error_response_serializer,
            "Validation error response.",
            validation_error_example,
        ),
    },
)
class GoogleLoginView(ResponseEnvelopeMixin, GenericAPIView):
    """Issue project JWTs after validating a Google OAuth authorization code."""

    permission_classes = [AllowAny]
    serializer_class = GoogleAuthSerializer

    def post(self, request, *args, **kwargs):
        """Exchange a Google authorization code and return project JWT credentials."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self.success(data=serializer.save(), message="Google login successful.")


@extend_schema(
    tags=["Authentication"],
    responses={
        200: response_with_examples(
            token_refresh_response_serializer,
            "Refresh token response.",
            token_refresh_success_example,
        ),
        400: response_with_examples(
            validation_error_response_serializer,
            "Validation error response.",
            validation_error_example,
        ),
    },
)
class CustomTokenRefreshView(TokenRefreshView):
    """Refresh an access token using a valid refresh token."""

    permission_classes = [AllowAny]
    serializer_class = CustomTokenRefreshSerializer

    def post(self, request, *args, **kwargs):
        """Return refreshed tokens in the standard response envelope."""
        response = super().post(request, *args, **kwargs)
        return success_response(
            "Token refreshed successfully.",
            data=response.data,
            status_code=response.status_code,
        )


@extend_schema(
    tags=["Authentication"],
    responses={
        200: response_with_examples(
            null_success_response_serializer,
            "Logout response.",
            openapi_example(
                "LogoutSuccess",
                {
                    "status": 200,
                    "message": "Logout successful.",
                    "data": None,
                },
                "Logout success response",
                status_codes=["200"],
            ),
        ),
        400: response_with_examples(
            validation_error_response_serializer,
            "Validation error response.",
            validation_error_example,
        ),
        401: response_with_examples(
            auth_error_response_serializer,
            "Authentication error response.",
            auth_error_example,
        ),
    },
)
class LogoutView(ResponseEnvelopeMixin, GenericAPIView):
    """Blacklist a refresh token so the current session can no longer be reused."""

    permission_classes = [IsAuthenticated]
    serializer_class = LogoutSerializer

    def post(self, request, *args, **kwargs):
        """Invalidate the supplied refresh token for the authenticated user."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(message="Logout successful.", data=None, status_code=status.HTTP_200_OK)


@extend_schema_view(
    get=extend_schema(
        tags=["Users"],
        responses={
            200: response_with_examples(
                profile_response_serializer,
                "Profile response.",
                profile_success_example,
            ),
            401: response_with_examples(
                auth_error_response_serializer,
                "Authentication error response.",
                auth_error_example,
            ),
        },
    ),
    patch=extend_schema(
        tags=["Users"],
        responses={
            200: response_with_examples(
                profile_response_serializer,
                "Profile update response.",
                openapi_example(
                    "ProfileUpdateSuccess",
                    {
                        "status": 200,
                        "message": "Profile updated successfully.",
                        "data": {
                            **user_summary_example,
                            "first_name": "Aarav",
                            "updated_at": 1773200800,
                        },
                    },
                    "Profile update success response",
                    status_codes=["200"],
                ),
            ),
            400: response_with_examples(
                validation_error_response_serializer,
                "Validation error response.",
                validation_error_example,
            ),
            401: response_with_examples(
                auth_error_response_serializer,
                "Authentication error response.",
                auth_error_example,
            ),
        },
    ),
    put=extend_schema(tags=["Users"], exclude=True)
)
class ProfileView(ResponseEnvelopeMixin, RetrieveUpdateAPIView):
    """Retrieve or update the authenticated user's own profile."""

    permission_classes = [IsAuthenticated]
    serializer_class = ProfileSerializer
    retrieve_message = "Profile retrieved successfully."
    update_message = "Profile updated successfully."

    def get_object(self):
        """Always scope profile operations to the authenticated user."""
        return self.request.user

    def retrieve(self, request, *args, **kwargs):
        """Return the authenticated user's profile details."""
        serializer = self.get_serializer(self.get_object())
        return self.success(data=serializer.data, message=self.retrieve_message)

    def partial_update(self, request, *args, **kwargs):
        """Apply a partial profile update for the authenticated user."""
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=serializer.data, message=self.update_message)

    def update(self, request, *args, **kwargs):
        """Replace profile fields that are allowed to be updated by the user."""
        serializer = self.get_serializer(self.get_object(), data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=serializer.data, message=self.update_message)


@extend_schema(
    tags=["Authentication"],
    responses={
        200: response_with_examples(
            null_success_response_serializer,
            "Change password response.",
            openapi_example(
                "ChangePasswordSuccess",
                {
                    "status": 200,
                    "message": "Password changed successfully.",
                    "data": None,
                },
                "Change password success response",
                status_codes=["200"],
            ),
        ),
        400: response_with_examples(
            validation_error_response_serializer,
            "Validation error response.",
            openapi_example(
                "ChangePasswordValidationError",
                {
                    "status": 400,
                    "data": None,
                    "message": "Validation error. Please check your input.",
                    "errors": {
                        "old_password": ["Old password is incorrect."],
                    },
                },
                "Change password validation error",
                status_codes=["400"],
            ),
        ),
        401: response_with_examples(
            auth_error_response_serializer,
            "Authentication error response.",
            auth_error_example,
        ),
    },
)
class ChangePasswordView(ResponseEnvelopeMixin, GenericAPIView):
    """Allow an authenticated user to change their password."""

    permission_classes = [IsAuthenticated]
    serializer_class = ChangePasswordSerializer

    def post(self, request, *args, **kwargs):
        """Validate the password change request and persist the new password."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=None, message="Password changed successfully.")


@extend_schema(
    tags=["Authentication"],
    responses={
        200: response_with_examples(
            null_success_response_serializer,
            "Forgot password response.",
            openapi_example(
                "ForgotPasswordSuccess",
                {
                    "status": 200,
                    "message": "If an account exists for this email, a password reset link has been sent.",
                    "data": None,
                },
                "Forgot password success response",
                status_codes=["200"],
            ),
        ),
        400: response_with_examples(
            validation_error_response_serializer,
            "Validation error response.",
            validation_error_example,
        ),
    },
)
class ForgotPasswordView(ResponseEnvelopeMixin, GenericAPIView):
    """Trigger the password reset email workflow for an existing account."""

    permission_classes = [AllowAny]
    serializer_class = ForgotPasswordSerializer

    def post(self, request, *args, **kwargs):
        """Accept an email address and trigger the reset flow when the user exists."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(
            data=None,
            message="If an account exists for this email, a password reset link has been sent.",
        )


@extend_schema(
    tags=["Authentication"],
    responses={
        200: response_with_examples(
            null_success_response_serializer,
            "Reset password response.",
            openapi_example(
                "ResetPasswordSuccess",
                {
                    "status": 200,
                    "message": "Password reset successfully.",
                    "data": None,
                },
                "Reset password success response",
                status_codes=["200"],
            ),
        ),
        400: response_with_examples(
            validation_error_response_serializer,
            "Validation error response.",
            openapi_example(
                "ResetPasswordValidationError",
                {
                    "status": 400,
                    "data": None,
                    "message": "Validation error. Please check your input.",
                    "errors": {
                        "token": ["Reset link is invalid or has expired."],
                    },
                },
                "Reset password validation error",
                status_codes=["400"],
            ),
        ),
    },
)
class ResetPasswordView(ResponseEnvelopeMixin, GenericAPIView):
    """Complete a password reset using a reset token and new password."""

    permission_classes = [AllowAny]
    serializer_class = ResetPasswordSerializer

    def post(self, request, *args, **kwargs):
        """Validate the reset token and save the new password."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=None, message="Password reset successfully.")


@extend_schema_view(
    list=extend_schema(tags=["Users"], responses={200: address_list_response_serializer}),
    create=extend_schema(tags=["Users"], responses={201: address_detail_response_serializer}),
    retrieve=extend_schema(tags=["Users"], responses={200: address_detail_response_serializer}),
    partial_update=extend_schema(tags=["Users"], responses={200: address_detail_response_serializer}),
    destroy=extend_schema(tags=["Users"], responses={200: null_success_response_serializer}),
)
class UserAddressViewSet(
    ResponseEnvelopeMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsAuthenticated]
    queryset = UserAddress.objects.none()
    lookup_field = "id"
    lookup_url_kwarg = "address_id"
    create_message = "Address created successfully."
    retrieve_message = "Address retrieved successfully."
    update_message = "Address updated successfully."
    delete_message = "Address deleted successfully."

    def get_queryset(self):
        return (
            UserAddress.objects.filter(user=self.request.user, is_deleted=False)
            .select_related("state", "city__state", "pincode__city__state")
            .order_by("-updated_at", "-created_at")
        )

    def get_serializer_class(self):
        if self.action in {"create", "partial_update", "update"}:
            return UserAddressWriteSerializer
        return UserAddressReadSerializer

    def list(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_queryset(), many=True)
        return self.success(data=serializer.data, message="Addresses retrieved successfully.")

    def retrieve(self, request, *args, **kwargs):
        serializer = self.get_serializer(get_object_or_404(self.get_queryset(), id=kwargs["address_id"]))
        return self.success(data=serializer.data, message=self.retrieve_message)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        address = serializer.save()
        return self.success(
            data=UserAddressReadSerializer(address).data,
            message=self.create_message,
            status_code=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        address = get_object_or_404(self.get_queryset(), id=kwargs["address_id"])
        serializer = self.get_serializer(address, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=serializer.data, message=self.update_message)

    def destroy(self, request, *args, **kwargs):
        address = get_object_or_404(self.get_queryset(), id=kwargs["address_id"])
        address.soft_delete()
        return self.success(data=None, message=self.delete_message)


@extend_schema(tags=["Users"], responses={200: state_list_response_serializer})
class StateListView(ResponseEnvelopeMixin, GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = StateSummarySerializer

    def get(self, request, *args, **kwargs):
        serializer = self.get_serializer(StateMaster.objects.all(), many=True)
        return self.success(data=serializer.data, message="States retrieved successfully.")


@extend_schema(tags=["Users"], responses={200: city_list_response_serializer})
class CityListView(ResponseEnvelopeMixin, GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = CitySummarySerializer

    def get(self, request, *args, **kwargs):
        queryset = CityMaster.objects.select_related("state").all()
        state_param = request.query_params.get("state")
        if state_param:
            queryset = queryset.filter(Q(state__id=state_param) | Q(state__code__iexact=state_param))
        serializer = self.get_serializer(queryset.order_by("name"), many=True)
        return self.success(data=serializer.data, message="Cities retrieved successfully.")


@extend_schema(tags=["Users"], responses={200: pincode_list_response_serializer})
class PincodeListView(ResponseEnvelopeMixin, GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = PincodeSummarySerializer

    def get(self, request, *args, **kwargs):
        queryset = PincodeMaster.objects.all()
        city_param = request.query_params.get("city")
        if city_param:
            queryset = queryset.filter(city_id=city_param)
        serializer = self.get_serializer(queryset.order_by("code"), many=True)
        return self.success(data=serializer.data, message="Pincodes retrieved successfully.")


@extend_schema_view(
    list=extend_schema(
        tags=["Users"],
        responses={
            200: response_with_examples(
                user_list_response_serializer,
                "Paginated user list response.",
                user_list_success_example,
            ),
            401: response_with_examples(
                auth_error_response_serializer,
                "Authentication error response.",
                auth_error_example,
            ),
            403: response_with_examples(
                permission_error_response_serializer,
                "Permission error response.",
                permission_error_example,
            ),
        },
    ),
    retrieve=extend_schema(
        tags=["Users"],
        responses={
            200: response_with_examples(
                user_detail_response_serializer,
                "User detail response.",
                user_detail_success_example,
            ),
            401: response_with_examples(
                auth_error_response_serializer,
                "Authentication error response.",
                auth_error_example,
            ),
            403: response_with_examples(
                permission_error_response_serializer,
                "Permission error response.",
                permission_error_example,
            ),
            404: response_with_examples(
                not_found_error_response_serializer,
                "Not found response.",
                not_found_error_example,
            ),
        },
    ),
    partial_update=extend_schema(
        tags=["Users"],
        responses={
            200: response_with_examples(
                user_detail_response_serializer,
                "User update response.",
                openapi_example(
                    "UserUpdateSuccess",
                    {
                        "status": 200,
                        "message": "User updated successfully.",
                        "data": {
                            **admin_user_example,
                            "role": "admin",
                            "updated_at": 1773200900,
                        },
                    },
                    "User update success response",
                    status_codes=["200"],
                ),
            ),
            400: response_with_examples(
                validation_error_response_serializer,
                "Validation error response.",
                validation_error_example,
            ),
            401: response_with_examples(
                auth_error_response_serializer,
                "Authentication error response.",
                auth_error_example,
            ),
            403: response_with_examples(
                permission_error_response_serializer,
                "Permission error response.",
                permission_error_example,
            ),
            404: response_with_examples(
                not_found_error_response_serializer,
                "Not found response.",
                not_found_error_example,
            ),
        },
    ),
    destroy=extend_schema(
        tags=["Users"],
        responses={
            200: response_with_examples(
                null_success_response_serializer,
                "User delete response.",
                openapi_example(
                    "UserDeleteSuccess",
                    {
                        "status": 200,
                        "message": "User deleted successfully.",
                        "data": None,
                    },
                    "User delete success response",
                    status_codes=["200"],
                ),
            ),
            401: response_with_examples(
                auth_error_response_serializer,
                "Authentication error response.",
                auth_error_example,
            ),
            403: response_with_examples(
                permission_error_response_serializer,
                "Permission error response.",
                permission_error_example,
            ),
            404: response_with_examples(
                not_found_error_response_serializer,
                "Not found response.",
                not_found_error_example,
            ),
        },
    ),
)
class UserViewSet(
    ResponseEnvelopeMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Administrative user management endpoints for listing and updating users."""

    permission_classes = [IsAuthenticated, IsAdmin]
    serializer_class = AdminUserUpdateSerializer
    lookup_field = "id"
    lookup_url_kwarg = "user_id"
    list_message = "Users retrieved successfully."
    retrieve_message = "User retrieved successfully."
    update_message = "User updated successfully."
    delete_message = "User deleted successfully."
    search_fields = ("email", "first_name", "last_name")
    ordering_fields = ("email", "first_name", "last_name", "role", "is_active", "created_at", "updated_at")
    ordering = ("-created_at",)

    def get_queryset(self):
        """Return the user queryset filtered by optional admin query parameters."""
        queryset = User.objects.all().order_by("-created_at")
        role = self.request.query_params.get("role")
        is_active = self.request.query_params.get("is_active")

        if role:
            queryset = queryset.filter(role=role)
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active.lower() == "true")
        return queryset

    def list(self, request, *args, **kwargs):
        """Return a paginated list of users for admins."""
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page, many=True)
        return self.paginated_response(self.paginator, serializer.data, self.list_message)

    def retrieve(self, request, *args, **kwargs):
        """Return a single user record for the requested user id."""
        user = get_object_or_404(User.objects.all(), id=kwargs["user_id"])
        serializer = self.get_serializer(user)
        return self.success(data=serializer.data, message=self.retrieve_message)

    def partial_update(self, request, *args, **kwargs):
        """Apply a partial administrative update to the selected user."""
        user = get_object_or_404(User.objects.all(), id=kwargs["user_id"])
        serializer = self.get_serializer(user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return self.success(data=serializer.data, message=self.update_message)

    def destroy(self, request, *args, **kwargs):
        """Soft delete a user account and deactivate access."""
        user = get_object_or_404(User.objects.all(), id=kwargs["user_id"])
        user.is_active = False
        user.soft_delete()
        return self.success(data=None, message=self.delete_message)
