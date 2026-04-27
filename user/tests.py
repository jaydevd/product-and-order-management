from django.core import mail
from django.test import override_settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework import serializers
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken
from unittest.mock import patch

from user.models import CityMaster, PincodeMaster, Role, StateMaster, User, UserAddress


class UserApiTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email="admin@example.com",
            password="AdminPass123!",
            first_name="Admin",
            last_name="User",
            role=Role.ADMIN,
            is_staff=True,
        )
        self.user = User.objects.create_user(
            email="user@example.com",
            password="UserPass123!",
            first_name="Normal",
            last_name="User",
            role=Role.USER,
        )
        self.state = StateMaster.objects.create(code="MH", name="Maharashtra")
        self.city = CityMaster.objects.create(state=self.state, name="Mumbai")
        self.pincode = PincodeMaster.objects.create(city=self.city, code="400001")

    def test_registration_forces_user_role(self):
        payload = {
            "email": "new@example.com",
            "password": "ComplexPass123!",
            "first_name": "New",
            "last_name": "User",
            "role": Role.ADMIN,
        }
        response = self.client.post("/user/auth/sign-up/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["status"], status.HTTP_400_BAD_REQUEST)
        self.assertIn("role", response.data["errors"])

    def test_health_check_is_public_and_returns_ready_status(self):
        response = self.client.get("/health/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["message"], "Health check passed.")
        self.assertEqual(
            response.data["data"],
            {
                "service": "ok",
                "database": "ok",
                "redis": "ok",
            },
        )

    def test_health_check_returns_503_when_database_check_fails(self):
        with patch("common.views.connections") as mocked_connections:
            mocked_cursor = mocked_connections.__getitem__.return_value.cursor.return_value.__enter__.return_value
            mocked_cursor.execute.side_effect = RuntimeError("Database unavailable")

            response = self.client.get("/health/")

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(response.data["message"], "Health check failed.")
        self.assertEqual(response.data["data"]["service"], "degraded")
        self.assertEqual(response.data["data"]["database"], "unavailable")
        self.assertEqual(response.data["data"]["redis"], "ok")

    def test_health_check_returns_503_when_redis_check_fails(self):
        with patch("common.views.cache") as mocked_cache:
            mocked_cache.set.side_effect = RuntimeError("Redis unavailable")

            response = self.client.get("/health/")

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(response.data["message"], "Health check failed.")
        self.assertEqual(response.data["data"]["service"], "degraded")
        self.assertEqual(response.data["data"]["database"], "ok")
        self.assertEqual(response.data["data"]["redis"], "unavailable")

    def test_registration_success(self):
        payload = {
            "email": "registered@example.com",
            "password": "ComplexPass123!",
            "first_name": "Registered",
            "last_name": "User",
        }
        response = self.client.post("/user/auth/sign-up/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["message"], "User registered successfully.")
        self.assertEqual(response.data["data"]["email"], payload["email"])
        self.assertEqual(response.data["data"]["role"], Role.USER)
        self.assertNotIn("role_display", response.data["data"])

    def test_login_returns_tokens_and_user(self):
        response = self.client.post(
            "/user/auth/login/",
            {"email": self.user.email, "password": "UserPass123!"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data["data"])
        self.assertIn("refresh", response.data["data"])
        self.assertEqual(response.data["data"]["user"]["id"], str(self.user.id))
        self.assertNotIn("role_display", response.data["data"]["user"])

    @override_settings(
        GOOGLE_OAUTH_CLIENT_ID="google-client-id",
        GOOGLE_OAUTH_CLIENT_SECRET="google-client-secret",
        GOOGLE_OAUTH_ALLOWED_REDIRECT_URIS=["http://localhost:3000/auth/google/callback"],
    )
    def test_google_login_links_existing_active_user_and_returns_tokens(self):
        with patch(
            "user.serializers.GoogleAuthSerializer._exchange_authorization_code",
            return_value={"id_token": "google-id-token"},
        ) as exchange_mock:
            with patch(
                "user.serializers.GoogleAuthSerializer._verify_id_token",
                return_value={
                    "iss": "accounts.google.com",
                    "email": self.user.email,
                    "email_verified": True,
                    "given_name": "Normal",
                    "family_name": "User",
                },
            ):
                response = self.client.post(
                    "/user/auth/google/",
                    {
                        "code": "auth-code",
                        "redirect_uri": "http://localhost:3000/auth/google/callback",
                    },
                    format="json",
                )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["message"], "Google login successful.")
        self.assertIn("access", response.data["data"])
        self.assertIn("refresh", response.data["data"])
        self.assertEqual(response.data["data"]["user"]["id"], str(self.user.id))
        self.assertEqual(AccessToken(response.data["data"]["access"])["role"], Role.USER)
        exchange_mock.assert_called_once_with(
            code="auth-code",
            redirect_uri="http://localhost:3000/auth/google/callback",
            client_id="google-client-id",
            client_secret="google-client-secret",
        )

    @override_settings(
        GOOGLE_OAUTH_CLIENT_ID="google-client-id",
        GOOGLE_OAUTH_CLIENT_SECRET="google-client-secret",
        GOOGLE_OAUTH_ALLOWED_REDIRECT_URIS=["http://localhost:3000/auth/google/callback"],
    )
    def test_google_login_creates_new_user_with_unusable_password(self):
        with patch(
            "user.serializers.GoogleAuthSerializer._exchange_authorization_code",
            return_value={"id_token": "google-id-token"},
        ):
            with patch(
                "user.serializers.GoogleAuthSerializer._verify_id_token",
                return_value={
                    "iss": "accounts.google.com",
                    "email": "google.user@example.com",
                    "email_verified": True,
                    "given_name": "Google",
                    "family_name": "User",
                },
            ):
                response = self.client.post(
                    "/user/auth/google/",
                    {
                        "code": "auth-code",
                        "redirect_uri": "http://localhost:3000/auth/google/callback",
                    },
                    format="json",
                )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        created_user = User.objects.get(email="google.user@example.com")
        self.assertEqual(created_user.role, Role.USER)
        self.assertEqual(created_user.first_name, "Google")
        self.assertEqual(created_user.last_name, "User")
        self.assertFalse(created_user.has_usable_password())
        self.assertEqual(response.data["data"]["user"]["id"], str(created_user.id))

    @override_settings(
        GOOGLE_OAUTH_CLIENT_ID="google-client-id",
        GOOGLE_OAUTH_CLIENT_SECRET="google-client-secret",
        GOOGLE_OAUTH_ALLOWED_REDIRECT_URIS=["http://localhost:3000/auth/google/callback"],
    )
    def test_google_login_rejects_unverified_email(self):
        with patch(
            "user.serializers.GoogleAuthSerializer._exchange_authorization_code",
            return_value={"id_token": "google-id-token"},
        ):
            with patch(
                "user.serializers.GoogleAuthSerializer._verify_id_token",
                return_value={
                    "iss": "accounts.google.com",
                    "email": "unverified@example.com",
                    "email_verified": False,
                    "given_name": "Unverified",
                    "family_name": "User",
                },
            ):
                response = self.client.post(
                    "/user/auth/google/",
                    {
                        "code": "auth-code",
                        "redirect_uri": "http://localhost:3000/auth/google/callback",
                    },
                    format="json",
                )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["errors"]["email"], ["Google account email must be verified."])

    @override_settings(
        GOOGLE_OAUTH_CLIENT_ID="google-client-id",
        GOOGLE_OAUTH_CLIENT_SECRET="google-client-secret",
        GOOGLE_OAUTH_ALLOWED_REDIRECT_URIS=["http://localhost:3000/auth/google/callback"],
    )
    def test_google_login_rejects_missing_code(self):
        response = self.client.post(
            "/user/auth/google/",
            {"redirect_uri": "http://localhost:3000/auth/google/callback"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("code", response.data["errors"])

    @override_settings(
        GOOGLE_OAUTH_CLIENT_ID="google-client-id",
        GOOGLE_OAUTH_CLIENT_SECRET="google-client-secret",
        GOOGLE_OAUTH_ALLOWED_REDIRECT_URIS=["http://localhost:3000/auth/google/callback"],
    )
    def test_google_login_rejects_invalid_code_exchange(self):
        with patch(
            "user.serializers.GoogleAuthSerializer._exchange_authorization_code",
            side_effect=serializers.ValidationError({"code": "Could not exchange Google authorization code."}),
        ):
            response = self.client.post(
                "/user/auth/google/",
                {
                    "code": "invalid-code",
                    "redirect_uri": "http://localhost:3000/auth/google/callback",
                },
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["errors"]["code"], ["Could not exchange Google authorization code."])

    @override_settings(
        GOOGLE_OAUTH_CLIENT_ID="google-client-id",
        GOOGLE_OAUTH_CLIENT_SECRET="google-client-secret",
        GOOGLE_OAUTH_ALLOWED_REDIRECT_URIS=["http://localhost:3000/auth/google/callback"],
    )
    def test_google_login_rejects_unallowed_redirect_uri(self):
        response = self.client.post(
            "/user/auth/google/",
            {
                "code": "auth-code",
                "redirect_uri": "http://localhost:3000/other/callback",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["errors"]["redirect_uri"], ["redirect_uri is not allowed."])

    @override_settings(
        GOOGLE_OAUTH_CLIENT_ID="",
        GOOGLE_OAUTH_CLIENT_SECRET="",
        GOOGLE_OAUTH_ALLOWED_REDIRECT_URIS=[],
    )
    def test_google_login_fails_cleanly_when_settings_are_missing(self):
        response = self.client.post(
            "/user/auth/google/",
            {"code": "auth-code", "redirect_uri": "http://localhost:3000/auth/google/callback"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["errors"]["google"], ["Google authentication is not configured."])

    @override_settings(
        GOOGLE_OAUTH_CLIENT_ID="google-client-id",
        GOOGLE_OAUTH_CLIENT_SECRET="google-client-secret",
        GOOGLE_OAUTH_ALLOWED_REDIRECT_URIS=["http://localhost:3000/auth/google/callback"],
    )
    def test_google_login_rejects_soft_deleted_matching_email(self):
        self.user.soft_delete()

        with patch(
            "user.serializers.GoogleAuthSerializer._exchange_authorization_code",
            return_value={"id_token": "google-id-token"},
        ):
            with patch(
                "user.serializers.GoogleAuthSerializer._verify_id_token",
                return_value={
                    "iss": "accounts.google.com",
                    "email": self.user.email,
                    "email_verified": True,
                    "given_name": "Normal",
                    "family_name": "User",
                },
            ):
                response = self.client.post(
                    "/user/auth/google/",
                    {
                        "code": "auth-code",
                        "redirect_uri": "http://localhost:3000/auth/google/callback",
                    },
                    format="json",
                )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["errors"]["email"], ["This account is no longer available."])

    def test_token_refresh_returns_envelope(self):
        refresh = str(RefreshToken.for_user(self.user))
        response = self.client.post("/user/auth/token/refresh/", {"refresh": refresh}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data["data"])
        self.assertIn("refresh", response.data["data"])

    def test_profile_retrieve_and_update(self):
        self.client.force_authenticate(self.user)
        UserAddress.objects.create(
            user=self.user,
            label="home",
            recipient_name="Asha Patel",
            block_number="12A",
            house_name="Sea View",
            street_area="Marine Drive",
            state=self.state,
            city=self.city,
            pincode=self.pincode,
        )

        get_response = self.client.get("/user/auth/profile/")
        patch_response = self.client.patch(
            "/user/auth/profile/",
            {"first_name": "Updated", "email": "updated@example.com", "primary_phone_number": "9876543210"},
            format="json",
        )

        self.assertEqual(get_response.status_code, status.HTTP_200_OK)
        self.assertEqual(get_response.data["data"]["id"], str(self.user.id))
        self.assertNotIn("role_display", get_response.data["data"])
        self.assertEqual(len(get_response.data["data"]["addresses"]), 1)
        self.assertNotIn("recipient_name", get_response.data["data"]["addresses"][0])
        self.assertNotIn("country_code", get_response.data["data"]["addresses"][0])
        self.assertEqual(patch_response.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_response.data["data"]["first_name"], "Updated")
        self.assertEqual(patch_response.data["data"]["primary_phone_number"], "9876543210")
        self.assertNotIn("role_display", patch_response.data["data"])
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "updated@example.com")

    def test_profile_update_ignores_read_only_fields_and_only_updates_authenticated_user(self):
        self.client.force_authenticate(self.user)

        response = self.client.patch(
            "/user/auth/profile/",
            {
                "id": str(self.admin.id),
                "role": Role.ADMIN,
                "email": "self-updated@example.com",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.admin.refresh_from_db()
        self.assertEqual(self.user.email, "self-updated@example.com")
        self.assertEqual(self.user.role, Role.USER)
        self.assertEqual(str(self.user.id), response.data["data"]["id"])
        self.assertEqual(self.admin.email, "admin@example.com")
        self.assertEqual(self.admin.role, Role.ADMIN)

    def test_profile_update_rejects_invalid_phone_number(self):
        self.client.force_authenticate(self.user)

        response = self.client.patch(
            "/user/auth/profile/",
            {"primary_phone_number": "12345"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("non_field_errors", response.data["errors"])

    def test_profile_update_rejects_duplicate_primary_and_alternate_phone_numbers(self):
        self.client.force_authenticate(self.user)

        response = self.client.patch(
            "/user/auth/profile/",
            {
                "primary_phone_number": "9876543210",
                "alternate_phone_number": "9876543210",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["errors"]["alternate_phone_number"],
            ["Alternate phone number must be different from primary phone number."],
        )

    def test_user_can_manage_own_addresses(self):
        self.client.force_authenticate(self.user)

        create_response = self.client.post(
            "/user/addresses/",
            {
                "label": "work",
                "block_number": "5B",
                "house_name": "Business Tower",
                "street_area": "BKC",
                "state": str(self.state.id),
                "city": str(self.city.id),
                "pincode": str(self.pincode.id),
            },
            format="json",
        )

        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        address_id = create_response.data["data"]["id"]
        self.assertNotIn("recipient_name", create_response.data["data"])
        self.assertNotIn("country_code", create_response.data["data"])

        list_response = self.client.get("/user/addresses/")
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_response.data["data"]), 1)
        self.assertNotIn("recipient_name", list_response.data["data"][0])
        self.assertNotIn("country_code", list_response.data["data"][0])

        patch_response = self.client.patch(
            f"/user/addresses/{address_id}/",
            {"label": "home"},
            format="json",
        )
        self.assertEqual(patch_response.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_response.data["data"]["label"], "home")
        self.assertNotIn("recipient_name", patch_response.data["data"])
        self.assertNotIn("country_code", patch_response.data["data"])

        retrieve_response = self.client.get(f"/user/addresses/{address_id}/")
        self.assertEqual(retrieve_response.status_code, status.HTTP_200_OK)
        self.assertNotIn("recipient_name", retrieve_response.data["data"])
        self.assertNotIn("country_code", retrieve_response.data["data"])

    def test_user_cannot_access_another_users_address(self):
        other_address = UserAddress.objects.create(
            user=self.admin,
            label="office",
            block_number="2",
            house_name="Admin House",
            street_area="Fort",
            state=self.state,
            city=self.city,
            pincode=self.pincode,
        )
        self.client.force_authenticate(self.user)

        response = self.client.get(f"/user/addresses/{other_address.id}/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_address_create_rejects_invalid_location_combination(self):
        other_state = StateMaster.objects.create(code="KA", name="Karnataka")
        other_city = CityMaster.objects.create(state=other_state, name="Bengaluru")
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/user/addresses/",
            {
                "label": "home",
                "block_number": "9",
                "house_name": "Mismatch",
                "street_area": "Street",
                "state": str(self.state.id),
                "city": str(other_city.id),
                "pincode": str(self.pincode.id),
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("city", response.data["errors"])

    def test_address_create_rejects_recipient_name_field(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/user/addresses/",
            {
                "label": "home",
                "recipient_name": "Asha Patel",
                "block_number": "12A",
                "house_name": "Sea View",
                "street_area": "Marine Drive",
                "state": str(self.state.id),
                "city": str(self.city.id),
                "pincode": str(self.pincode.id),
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["errors"]["recipient_name"], ["This field is not allowed."])

    def test_location_apis_return_states_cities_and_pincodes(self):
        self.client.force_authenticate(self.user)

        state_response = self.client.get("/user/location/states/")
        city_response = self.client.get(f"/user/location/cities/?state={self.state.id}")
        pincode_response = self.client.get(f"/user/location/pincodes/?city={self.city.id}")

        self.assertEqual(state_response.status_code, status.HTTP_200_OK)
        self.assertTrue(any(item["id"] == str(self.state.id) for item in state_response.data["data"]))
        self.assertEqual(city_response.status_code, status.HTTP_200_OK)
        self.assertEqual(city_response.data["data"][0]["state"]["id"], str(self.state.id))
        self.assertEqual(pincode_response.status_code, status.HTTP_200_OK)
        self.assertEqual(pincode_response.data["data"][0]["code"], "400001")

    def test_change_password(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/user/auth/change-password/",
            {
                "old_password": "UserPass123!",
                "new_password": "NewPass123!",
                "confirm_password": "NewPass123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(User.objects.get(id=self.user.id).check_password("NewPass123!"))

    def test_change_password_requires_authentication(self):
        response = self.client.post(
            "/user/auth/change-password/",
            {
                "old_password": "UserPass123!",
                "new_password": "NewPass123!",
                "confirm_password": "NewPass123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_change_password_rejects_invalid_old_password(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/user/auth/change-password/",
            {
                "old_password": "WrongPass123!",
                "new_password": "NewPass123!",
                "confirm_password": "NewPass123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["errors"]["old_password"], ["Old password is incorrect."])

    def test_forgot_password_sends_email_for_existing_user(self):
        response = self.client.post(
            "/user/auth/forgot-password/",
            {"email": self.user.email},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Reset Password", mail.outbox[0].body)
        self.assertNotIn("http://localhost:3000/reset-password", mail.outbox[0].body)
        self.assertEqual(len(mail.outbox[0].alternatives), 1)
        html_body = mail.outbox[0].alternatives[0][0]
        self.assertIn("http://localhost:3000/reset-password?uid=", html_body)
        self.assertIn("Reset Password", html_body)
        self.assertIn("Account Security", html_body)

    def test_forgot_password_returns_generic_success_for_unknown_email(self):
        response = self.client.post(
            "/user/auth/forgot-password/",
            {"email": "missing@example.com"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["message"],
            "If an account exists for this email, a password reset link has been sent.",
        )
        self.assertEqual(len(mail.outbox), 0)

    def test_forgot_password_logs_and_returns_global_500_on_email_failure(self):
        with patch("user.serializers.send_password_reset_email", side_effect=RuntimeError("SMTP unavailable")):
            with self.assertLogs("user", level="ERROR") as captured_logs:
                response = self.client.post(
                    "/user/auth/forgot-password/",
                    {"email": self.user.email},
                    format="json",
                )

        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertEqual(response.data["message"], "An unexpected error occurred.")
        self.assertEqual(response.data["errors"]["detail"], "Internal server error.")
        self.assertTrue(any("Password reset email failed." in message for message in captured_logs.output))

    def test_reset_password(self):
        token_generator = PasswordResetTokenGenerator()
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = token_generator.make_token(self.user)

        response = self.client.post(
            "/user/auth/reset-password/",
            {
                "uid": uid,
                "token": token,
                "new_password": "ResetPass123!",
                "confirm_password": "ResetPass123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("ResetPass123!"))

        old_login = self.client.post(
            "/user/auth/login/",
            {"email": self.user.email, "password": "UserPass123!"},
            format="json",
        )
        new_login = self.client.post(
            "/user/auth/login/",
            {"email": self.user.email, "password": "ResetPass123!"},
            format="json",
        )

        self.assertEqual(old_login.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(new_login.status_code, status.HTTP_200_OK)

    def test_reset_password_rejects_invalid_uid(self):
        token_generator = PasswordResetTokenGenerator()
        token = token_generator.make_token(self.user)

        response = self.client.post(
            "/user/auth/reset-password/",
            {
                "uid": "invalid-uid",
                "token": token,
                "new_password": "ResetPass123!",
                "confirm_password": "ResetPass123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["errors"]["uid"], ["Reset link is invalid or has expired."])

    def test_reset_password_rejects_invalid_token(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))

        response = self.client.post(
            "/user/auth/reset-password/",
            {
                "uid": uid,
                "token": "invalid-token",
                "new_password": "ResetPass123!",
                "confirm_password": "ResetPass123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["errors"]["token"], ["Reset link is invalid or has expired."])

    def test_reset_password_rejects_expired_token(self):
        token_generator = PasswordResetTokenGenerator()
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = token_generator.make_token(self.user)
        self.user.set_password("AnotherPass123!")
        self.user.save(update_fields=["password", "updated_at"])

        response = self.client.post(
            "/user/auth/reset-password/",
            {
                "uid": uid,
                "token": token,
                "new_password": "ResetPass123!",
                "confirm_password": "ResetPass123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["errors"]["token"], ["Reset link is invalid or has expired."])

    def test_reset_password_rejects_mismatched_confirmation(self):
        token_generator = PasswordResetTokenGenerator()
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = token_generator.make_token(self.user)

        response = self.client.post(
            "/user/auth/reset-password/",
            {
                "uid": uid,
                "token": token,
                "new_password": "ResetPass123!",
                "confirm_password": "DifferentPass123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["errors"]["confirm_password"], ["New passwords do not match."])

    def test_reset_password_enforces_password_validation(self):
        token_generator = PasswordResetTokenGenerator()
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = token_generator.make_token(self.user)

        response = self.client.post(
            "/user/auth/reset-password/",
            {
                "uid": uid,
                "token": token,
                "new_password": "12345678",
                "confirm_password": "12345678",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("new_password", response.data["errors"])

    def test_logout_blacklists_refresh_token(self):
        self.client.force_authenticate(self.user)
        refresh = str(RefreshToken.for_user(self.user))

        response = self.client.post("/user/auth/logout/", {"refresh": refresh}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["message"], "Logout successful.")

    def test_logout_logs_and_returns_global_500_when_blacklist_fails(self):
        self.client.force_authenticate(self.user)
        refresh = str(RefreshToken.for_user(self.user))

        with patch("user.serializers.RefreshToken.blacklist", side_effect=RuntimeError("Blacklist store unavailable")):
            with self.assertLogs("user", level="ERROR") as captured_logs:
                response = self.client.post("/user/auth/logout/", {"refresh": refresh}, format="json")

        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertEqual(response.data["message"], "An unexpected error occurred.")
        self.assertEqual(response.data["errors"]["detail"], "Internal server error.")
        self.assertTrue(any("Refresh token blacklist failed." in message for message in captured_logs.output))

    def test_admin_can_list_and_soft_delete_users(self):
        UserAddress.objects.create(
            user=self.user,
            label="home",
            recipient_name="Asha Patel",
            block_number="12A",
            house_name="Sea View",
            street_area="Marine Drive",
            state=self.state,
            city=self.city,
            pincode=self.pincode,
        )
        self.client.force_authenticate(self.admin)

        list_response = self.client.get("/user/users/")
        delete_response = self.client.delete(f"/user/users/{self.user.id}/")

        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(list_response.data["data"]["pagination"]["total_items"], 2)
        managed_user = next(item for item in list_response.data["data"]["items"] if item["id"] == str(self.user.id))
        self.assertEqual(len(managed_user["addresses"]), 1)
        self.assertNotIn("recipient_name", managed_user["addresses"][0])
        self.assertNotIn("country_code", managed_user["addresses"][0])
        self.assertEqual(delete_response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_deleted)
        self.assertFalse(self.user.is_active)

    def test_admin_user_list_supports_explicit_ordering(self):
        User.objects.create_user(
            email="aaa@example.com",
            password="AaaPass123!",
            first_name="Aaron",
            last_name="Able",
            role=Role.USER,
        )
        self.client.force_authenticate(self.admin)

        ascending_response = self.client.get("/user/users/?ordering=email")
        descending_response = self.client.get("/user/users/?ordering=-email")

        self.assertEqual(ascending_response.status_code, status.HTTP_200_OK)
        self.assertEqual(descending_response.status_code, status.HTTP_200_OK)
        self.assertEqual(ascending_response.data["data"]["items"][0]["email"], "aaa@example.com")
        self.assertEqual(descending_response.data["data"]["items"][0]["email"], "user@example.com")

    def test_admin_user_list_searches_by_email_first_name_and_last_name(self):
        searchable_user = User.objects.create_user(
            email="riya.shah@example.com",
            password="SearchPass123!",
            first_name="Riya",
            last_name="Shah",
            role=Role.USER,
        )
        self.client.force_authenticate(self.admin)

        email_response = self.client.get("/user/users/?search=riya.shah")
        first_name_response = self.client.get("/user/users/?search=riya")
        last_name_response = self.client.get("/user/users/?search=shah")

        self.assertEqual(email_response.status_code, status.HTTP_200_OK)
        self.assertEqual(first_name_response.status_code, status.HTTP_200_OK)
        self.assertEqual(last_name_response.status_code, status.HTTP_200_OK)
        self.assertEqual(email_response.data["data"]["pagination"]["total_items"], 1)
        self.assertEqual(first_name_response.data["data"]["pagination"]["total_items"], 1)
        self.assertEqual(last_name_response.data["data"]["pagination"]["total_items"], 1)
        self.assertEqual(email_response.data["data"]["items"][0]["id"], str(searchable_user.id))
        self.assertEqual(first_name_response.data["data"]["items"][0]["id"], str(searchable_user.id))
        self.assertEqual(last_name_response.data["data"]["items"][0]["id"], str(searchable_user.id))

    def test_admin_user_list_search_combines_with_role_and_is_active_filters(self):
        matching_user = User.objects.create_user(
            email="asha.user@example.com",
            password="SearchPass123!",
            first_name="Asha",
            last_name="Patel",
            role=Role.USER,
            is_active=True,
        )
        User.objects.create_user(
            email="asha.manager@example.com",
            password="SearchPass123!",
            first_name="Asha",
            last_name="Manager",
            role=Role.MANAGER,
            is_active=True,
        )
        User.objects.create_user(
            email="inactive.asha@example.com",
            password="SearchPass123!",
            first_name="Asha",
            last_name="Inactive",
            role=Role.USER,
            is_active=False,
        )
        self.client.force_authenticate(self.admin)

        response = self.client.get("/user/users/?search=asha&role=user&is_active=true")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["pagination"]["total_items"], 1)
        self.assertEqual(response.data["data"]["items"][0]["id"], str(matching_user.id))

    def test_admin_can_update_another_user(self):
        self.client.force_authenticate(self.admin)

        response = self.client.patch(
            f"/user/users/{self.user.id}/",
            {
                "email": "managed@example.com",
                "first_name": "Managed",
                "role": Role.MANAGER,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "managed@example.com")
        self.assertEqual(self.user.first_name, "Managed")
        self.assertEqual(self.user.role, Role.MANAGER)

    def test_non_admin_cannot_manage_users(self):
        self.client.force_authenticate(self.user)
        response = self.client.get("/user/users/")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data["status"], status.HTTP_403_FORBIDDEN)

    def test_non_admin_cannot_update_another_user_via_admin_endpoint(self):
        self.client.force_authenticate(self.user)

        response = self.client.patch(
            f"/user/users/{self.admin.id}/",
            {"first_name": "Hacked"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.first_name, "Admin")


class UserModelTests(APITestCase):
    def test_user_uses_uuid_and_unix_timestamps(self):
        user = User.objects.create_user(email="uuid@example.com", password="UuidPass123!")

        self.assertIsInstance(str(user.id), str)
        self.assertIsInstance(user.created_at, int)
        self.assertIsInstance(user.updated_at, int)
