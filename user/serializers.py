import logging

from django.contrib.auth import password_validation
from django.contrib.auth.models import update_last_login
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from user.emailing import send_password_reset_email
from user.models import Role, User


password_reset_token_generator = PasswordResetTokenGenerator()
logger = logging.getLogger(__name__)


class UserSummarySerializer(serializers.ModelSerializer):
    """Serialize the public user fields returned by authentication endpoints."""

    id = serializers.UUIDField(format="hex_verbose", read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class RegisterSerializer(serializers.ModelSerializer):
    """Validate and create a user account through the public sign-up API."""

    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    password = serializers.CharField(write_only=True, min_length=8, style={"input_type": "password"})
    role = serializers.ChoiceField(choices=Role.choices, required=False, default=Role.USER)

    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "password", "role", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_email(self, value):
        """Reject registration when the email already exists in any user state."""
        if User.all_objects.filter(email=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value

    def validate_role(self, value):
        """Prevent public registration from assigning elevated roles."""
        if value != Role.USER:
            raise serializers.ValidationError("Public registration can only create users with the user role.")
        return value

    def validate(self, attrs):
        """Run Django password validators against the submitted registration data."""
        temp_user = User(
            email=attrs.get("email"),
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        password_validation.validate_password(attrs["password"], temp_user)
        return attrs

    def create(self, validated_data):
        """Create a new user while forcing the role to the public default."""
        validated_data["role"] = Role.USER
        return User.objects.create_user(**validated_data)


class ProfileSerializer(serializers.ModelSerializer):
    """Serialize the authenticated user's editable profile fields."""

    id = serializers.UUIDField(format="hex_verbose", read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "role",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "role", "created_at", "updated_at")

    def validate_email(self, value):
        """Ensure the updated profile email remains unique across users."""
        user = self.instance
        if User.all_objects.exclude(id=user.id).filter(email=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value


class ChangePasswordSerializer(serializers.Serializer):
    """Validate and persist a password change for the authenticated user."""

    old_password = serializers.CharField(write_only=True, style={"input_type": "password"})
    new_password = serializers.CharField(write_only=True, min_length=8, style={"input_type": "password"})
    confirm_password = serializers.CharField(write_only=True, min_length=8, style={"input_type": "password"})

    def validate(self, attrs):
        """Validate the old password, confirmation pair, and password strength."""
        user = self.context["request"].user
        old_password = attrs["old_password"]
        new_password = attrs["new_password"]
        confirm_password = attrs["confirm_password"]

        if not user.check_password(old_password):
            raise serializers.ValidationError({"old_password": "Old password is incorrect."})
        if new_password != confirm_password:
            raise serializers.ValidationError({"confirm_password": "New passwords do not match."})
        if old_password == new_password:
            raise serializers.ValidationError({"new_password": "New password must be different from the old password."})

        try:
            password_validation.validate_password(new_password, user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": list(exc.messages)})
        return attrs

    def save(self, **kwargs):
        """Persist the new password for the authenticated user."""
        user = self.context["request"].user
        try:
            user.set_password(self.validated_data["new_password"])
            user.save(update_fields=["password", "updated_at"])
        except Exception:
            logger.exception(
                "Password change failed.",
                extra={"serializer": "ChangePasswordSerializer", "user_id": str(user.id)},
            )
            raise
        return user


class ForgotPasswordSerializer(serializers.Serializer):
    """Resolve a user from email and trigger the password reset email flow."""

    email = serializers.EmailField()

    def save(self, **kwargs):
        """Send a reset email when the submitted address belongs to an active user."""
        email = self.validated_data["email"]
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if not user:
            return None

        try:
            send_password_reset_email(user)
        except Exception:
            logger.exception(
                "Password reset email failed.",
                extra={"serializer": "ForgotPasswordSerializer", "email": email, "user_id": str(user.id)},
            )
            raise
        return user


class ResetPasswordSerializer(serializers.Serializer):
    """Validate a reset token and save the supplied replacement password."""

    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, min_length=8, style={"input_type": "password"})
    confirm_password = serializers.CharField(write_only=True, min_length=8, style={"input_type": "password"})

    default_error_messages = {
        "invalid_link": "Reset link is invalid or has expired.",
    }

    def validate(self, attrs):
        """Validate reset credentials and attach the resolved user to the payload."""
        new_password = attrs["new_password"]
        confirm_password = attrs["confirm_password"]

        if new_password != confirm_password:
            raise serializers.ValidationError({"confirm_password": "New passwords do not match."})

        try:
            user_id = force_str(urlsafe_base64_decode(attrs["uid"]))
            user = User.objects.get(pk=user_id, is_active=True)
        except (TypeError, ValueError, OverflowError, DjangoValidationError, User.DoesNotExist):
            raise serializers.ValidationError({"uid": self.error_messages["invalid_link"]})

        if not password_reset_token_generator.check_token(user, attrs["token"]):
            raise serializers.ValidationError({"token": self.error_messages["invalid_link"]})

        try:
            password_validation.validate_password(new_password, user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": list(exc.messages)})
        attrs["user"] = user
        return attrs

    def save(self, **kwargs):
        """Persist the new password for the user resolved from the reset token."""
        user = self.validated_data["user"]
        try:
            user.set_password(self.validated_data["new_password"])
            user.save(update_fields=["password", "updated_at"])
        except Exception:
            logger.exception(
                "Password reset save failed.",
                extra={"serializer": "ResetPasswordSerializer", "user_id": str(user.id)},
            )
            raise
        return user


class AdminUserUpdateSerializer(serializers.ModelSerializer):
    """Serialize the fields admins are allowed to update for another user."""

    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    role = serializers.ChoiceField(choices=Role.choices, required=False)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_email(self, value):
        """Keep admin-driven email updates unique across all users."""
        user = self.instance
        if User.all_objects.exclude(id=user.id).filter(email=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value


class LogoutSerializer(serializers.Serializer):
    """Validate and blacklist a refresh token during logout."""

    refresh = serializers.CharField()

    def save(self, **kwargs):
        """Blacklist the submitted refresh token so it cannot be reused."""
        refresh_token = self.validated_data["refresh"]
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except Exception:
            logger.exception(
                "Refresh token blacklist failed.",
                extra={"serializer": "LogoutSerializer"},
            )
            raise


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Customize the login response by returning user details with JWTs."""

    username_field = User.EMAIL_FIELD

    @classmethod
    def get_token(cls, user):
        """Attach the user's role to the generated token payload."""
        token = super().get_token(user)
        token["role"] = user.role
        return token

    def validate(self, attrs):
        """Return access, refresh, and normalized user summary data."""
        data = super().validate(attrs)
        user_data = UserSummarySerializer(self.user).data
        update_last_login(None, self.user)
        return {
            "access": data["access"],
            "refresh": data["refresh"],
            "user": user_data,
        }


class CustomTokenRefreshSerializer(TokenRefreshSerializer):
    """Return a normalized token refresh payload."""

    def validate(self, attrs):
        """Return refreshed tokens in the project response shape."""
        data = super().validate(attrs)
        return {
            "access": data["access"],
            "refresh": data.get("refresh", attrs["refresh"]),
        }
