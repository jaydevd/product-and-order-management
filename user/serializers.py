import logging
from importlib import import_module

from django.conf import settings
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
from user.models import CityMaster, PincodeMaster, Role, StateMaster, User, UserAddress
from user.validators import INDIA_COUNTRY_CODE, phone_number_validator


password_reset_token_generator = PasswordResetTokenGenerator()
logger = logging.getLogger(__name__)

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


def _validate_phone_number(value):
    if value in (None, ""):
        return value
    try:
        phone_number_validator(value)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages))
    return value


def _validate_distinct_phone_numbers(primary_phone_number, alternate_phone_number):
    if primary_phone_number and alternate_phone_number and primary_phone_number == alternate_phone_number:
        raise serializers.ValidationError(
            {"alternate_phone_number": "Alternate phone number must be different from primary phone number."}
        )


def _validate_address_location(state, city, pincode):
    if city.state_id != state.id:
        raise serializers.ValidationError({"city": "Selected city does not belong to the selected state."})
    if pincode.city_id != city.id:
        raise serializers.ValidationError({"pincode": "Selected pincode does not belong to the selected city."})


class StateSummarySerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(format="hex_verbose", read_only=True)

    class Meta:
        model = StateMaster
        fields = ("id", "code", "name")
        read_only_fields = fields


class CitySummarySerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    state = StateSummarySerializer(read_only=True)

    class Meta:
        model = CityMaster
        fields = ("id", "name", "state")
        read_only_fields = fields


class PincodeSummarySerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(format="hex_verbose", read_only=True)

    class Meta:
        model = PincodeMaster
        fields = ("id", "code")
        read_only_fields = fields


class UserAddressReadSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    state = StateSummarySerializer(read_only=True)
    city = CitySummarySerializer(read_only=True)
    pincode = PincodeSummarySerializer(read_only=True)

    class Meta:
        model = UserAddress
        fields = (
            "id",
            "label",
            "block_number",
            "house_name",
            "street_area",
            "landmark",
            "state",
            "city",
            "pincode",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class UserAddressWriteSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    state = serializers.PrimaryKeyRelatedField(queryset=StateMaster.objects.all())
    city = serializers.PrimaryKeyRelatedField(queryset=CityMaster.objects.select_related("state").all())
    pincode = serializers.PrimaryKeyRelatedField(queryset=PincodeMaster.objects.select_related("city__state").all())

    class Meta:
        model = UserAddress
        fields = (
            "id",
            "label",
            "block_number",
            "house_name",
            "street_area",
            "landmark",
            "state",
            "city",
            "pincode",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate(self, attrs):
        instance = getattr(self, "instance", None)
        state = attrs.get("state", getattr(instance, "state", None))
        city = attrs.get("city", getattr(instance, "city", None))
        pincode = attrs.get("pincode", getattr(instance, "pincode", None))

        if state and city and pincode:
            _validate_address_location(state, city, pincode)
        return attrs

    def create(self, validated_data):
        return UserAddress.objects.create(user=self.context["request"].user, **validated_data)

    def to_representation(self, instance):
        return UserAddressReadSerializer(instance, context=self.context).data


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
            "primary_phone_number",
            "alternate_phone_number",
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
    primary_phone_number = serializers.CharField(required=False, allow_blank=True, max_length=10)
    alternate_phone_number = serializers.CharField(required=False, allow_blank=True, max_length=10)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "password",
            "primary_phone_number",
            "alternate_phone_number",
            "role",
            "created_at",
            "updated_at",
        )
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
        attrs["primary_phone_number"] = _validate_phone_number(attrs.get("primary_phone_number", ""))
        attrs["alternate_phone_number"] = _validate_phone_number(attrs.get("alternate_phone_number", ""))
        _validate_distinct_phone_numbers(attrs.get("primary_phone_number"), attrs.get("alternate_phone_number"))
        password_validation.validate_password(attrs["password"], temp_user)
        return attrs

    def create(self, validated_data):
        """Create a new user while forcing the role to the public default."""
        validated_data["role"] = Role.USER
        return User.objects.create_user(**validated_data)


class ProfileSerializer(serializers.ModelSerializer):
    """Serialize the authenticated user's editable profile fields."""

    id = serializers.UUIDField(format="hex_verbose", read_only=True)
    primary_phone_number = serializers.CharField(required=False, allow_blank=True, max_length=10)
    alternate_phone_number = serializers.CharField(required=False, allow_blank=True, max_length=10)
    addresses = UserAddressReadSerializer(many=True, read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "primary_phone_number",
            "alternate_phone_number",
            "addresses",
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

    def validate(self, attrs):
        primary_phone_number = _validate_phone_number(
            attrs.get("primary_phone_number", getattr(self.instance, "primary_phone_number", ""))
        )
        alternate_phone_number = _validate_phone_number(
            attrs.get("alternate_phone_number", getattr(self.instance, "alternate_phone_number", ""))
        )
        attrs["primary_phone_number"] = primary_phone_number
        attrs["alternate_phone_number"] = alternate_phone_number
        _validate_distinct_phone_numbers(primary_phone_number, alternate_phone_number)
        return attrs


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
    primary_phone_number = serializers.CharField(required=False, allow_blank=True, max_length=10)
    alternate_phone_number = serializers.CharField(required=False, allow_blank=True, max_length=10)
    addresses = UserAddressReadSerializer(many=True, read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "primary_phone_number",
            "alternate_phone_number",
            "addresses",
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

    def validate(self, attrs):
        primary_phone_number = _validate_phone_number(
            attrs.get("primary_phone_number", getattr(self.instance, "primary_phone_number", ""))
        )
        alternate_phone_number = _validate_phone_number(
            attrs.get("alternate_phone_number", getattr(self.instance, "alternate_phone_number", ""))
        )
        attrs["primary_phone_number"] = primary_phone_number
        attrs["alternate_phone_number"] = alternate_phone_number
        _validate_distinct_phone_numbers(primary_phone_number, alternate_phone_number)
        return attrs


class OrderAddressSeedSerializer(serializers.Serializer):
    label = serializers.CharField(required=False, allow_blank=True, default="")
    recipient_name = serializers.CharField(required=False, allow_blank=True, default="")
    block_number = serializers.CharField(max_length=100)
    house_name = serializers.CharField(max_length=255)
    street_area = serializers.CharField(max_length=255)
    landmark = serializers.CharField(required=False, allow_blank=True, default="")
    state = serializers.PrimaryKeyRelatedField(queryset=StateMaster.objects.all())
    city = serializers.PrimaryKeyRelatedField(queryset=CityMaster.objects.select_related("state").all())
    pincode = serializers.PrimaryKeyRelatedField(queryset=PincodeMaster.objects.select_related("city__state").all())

    def validate(self, attrs):
        _validate_address_location(attrs["state"], attrs["city"], attrs["pincode"])
        return attrs

    def to_user_address_payload(self):
        validated_data = dict(self.validated_data)
        validated_data["label"] = ""
        return validated_data


class LocationSummarySerializer(serializers.Serializer):
    country_code = serializers.CharField(default=INDIA_COUNTRY_CODE, read_only=True)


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


class GoogleAuthSerializer(serializers.Serializer):
    """Exchange a Google authorization code for project JWT credentials."""

    code = serializers.CharField(write_only=True, trim_whitespace=True)
    redirect_uri = serializers.CharField(write_only=True, required=False, allow_blank=False)

    default_error_messages = {
        "missing_config": "Google authentication is not configured.",
        "redirect_uri_required": "redirect_uri is required when multiple Google redirect URIs are configured.",
        "redirect_uri_not_allowed": "redirect_uri is not allowed.",
        "token_exchange_failed": "Could not exchange Google authorization code.",
        "missing_id_token": "Google token response did not include an ID token.",
        "invalid_id_token": "Google ID token is invalid.",
        "email_required": "Google account email is required.",
        "email_unverified": "Google account email must be verified.",
        "deleted_user": "This account is no longer available.",
        "name_required": "Google account must include first and last name.",
    }

    def validate(self, attrs):
        client_id = getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "")
        client_secret = getattr(settings, "GOOGLE_OAUTH_CLIENT_SECRET", "")
        allowed_redirect_uris = getattr(settings, "GOOGLE_OAUTH_ALLOWED_REDIRECT_URIS", [])

        if not client_id or not client_secret or not allowed_redirect_uris:
            raise serializers.ValidationError({"google": self.error_messages["missing_config"]})

        redirect_uri = attrs.get("redirect_uri")
        if not redirect_uri:
            if len(allowed_redirect_uris) != 1:
                raise serializers.ValidationError({"redirect_uri": self.error_messages["redirect_uri_required"]})
            redirect_uri = allowed_redirect_uris[0]
        elif redirect_uri not in allowed_redirect_uris:
            raise serializers.ValidationError({"redirect_uri": self.error_messages["redirect_uri_not_allowed"]})

        token_data = self._exchange_authorization_code(
            code=attrs["code"],
            redirect_uri=redirect_uri,
            client_id=client_id,
            client_secret=client_secret,
        )
        id_token = token_data.get("id_token")
        if not id_token:
            raise serializers.ValidationError({"code": self.error_messages["missing_id_token"]})

        google_user = self._verify_id_token(id_token=id_token, client_id=client_id)
        user = self._resolve_user(google_user)
        attrs["user"] = user
        return attrs

    def _exchange_authorization_code(self, *, code, redirect_uri, client_id, client_secret):
        try:
            requests = import_module("requests")
        except ImportError as exc:
            logger.exception("Google auth dependency is missing.", extra={"serializer": "GoogleAuthSerializer"})
            raise serializers.ValidationError({"google": self.error_messages["missing_config"]}) from exc

        payload = {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }

        try:
            response = requests.post(GOOGLE_TOKEN_URL, data=payload, timeout=10)
            token_data = response.json()
        except Exception as exc:
            logger.warning(
                "Google authorization code exchange failed.",
                extra={"serializer": "GoogleAuthSerializer"},
            )
            raise serializers.ValidationError({"code": self.error_messages["token_exchange_failed"]}) from exc

        if response.status_code >= 400:
            raise serializers.ValidationError({"code": self.error_messages["token_exchange_failed"]})
        return token_data

    def _verify_id_token(self, *, id_token, client_id):
        try:
            google_requests = import_module("google.auth.transport.requests")
            google_id_token = import_module("google.oauth2.id_token")
        except ImportError as exc:
            logger.exception("Google auth dependency is missing.", extra={"serializer": "GoogleAuthSerializer"})
            raise serializers.ValidationError({"google": self.error_messages["missing_config"]}) from exc

        try:
            request = google_requests.Request()
            token_info = google_id_token.verify_oauth2_token(id_token, request, client_id)
        except Exception as exc:
            raise serializers.ValidationError({"code": self.error_messages["invalid_id_token"]}) from exc

        if token_info.get("iss") not in GOOGLE_ISSUERS:
            raise serializers.ValidationError({"code": self.error_messages["invalid_id_token"]})
        return token_info

    def _resolve_user(self, google_user):
        email = google_user.get("email")
        if not email:
            raise serializers.ValidationError({"email": self.error_messages["email_required"]})
        if google_user.get("email_verified") is not True:
            raise serializers.ValidationError({"email": self.error_messages["email_unverified"]})

        existing_user = User.all_objects.filter(email__iexact=email).first()
        if existing_user:
            if existing_user.is_deleted or not existing_user.is_active:
                raise serializers.ValidationError({"email": self.error_messages["deleted_user"]})
            return existing_user

        first_name, last_name = self._extract_names(google_user)
        if not first_name or not last_name:
            raise serializers.ValidationError({"name": self.error_messages["name_required"]})

        user = User(email=User.objects.normalize_email(email), first_name=first_name, last_name=last_name, role=Role.USER)
        user.set_unusable_password()
        user.save()
        return user

    def _extract_names(self, google_user):
        first_name = (google_user.get("given_name") or "").strip()
        last_name = (google_user.get("family_name") or "").strip()
        full_name = (google_user.get("name") or "").strip()

        if (not first_name or not last_name) and full_name:
            name_parts = full_name.split()
            if not first_name and name_parts:
                first_name = name_parts[0]
            if not last_name and len(name_parts) > 1:
                last_name = " ".join(name_parts[1:])

        return first_name, last_name

    def save(self, **kwargs):
        user = self.validated_data["user"]
        refresh = CustomTokenObtainPairSerializer.get_token(user)
        update_last_login(None, user)
        return {
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "user": UserSummarySerializer(user).data,
        }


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
