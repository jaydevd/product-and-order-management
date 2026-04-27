from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from common.views import HealthCheckView
from user.views import (
    ChangePasswordView,
    CustomTokenRefreshView,
    ForgotPasswordView,
    GoogleLoginView,
    LoginView,
    LogoutView,
    RegisterView,
    ResetPasswordView,
)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", HealthCheckView.as_view(), name="health-check"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("user/auth/sign-up/", RegisterView.as_view(), name="user-sign-up"),
    path("user/auth/login/", LoginView.as_view(), name="user-login"),
    path("user/auth/google/", GoogleLoginView.as_view(), name="user-google-login"),
    path("user/auth/token/refresh/", CustomTokenRefreshView.as_view(), name="user-token-refresh"),
    path("user/auth/logout/", LogoutView.as_view(), name="user-logout"),
    path("user/auth/change-password/", ChangePasswordView.as_view(), name="user-change-password"),
    path("user/auth/forgot-password/", ForgotPasswordView.as_view(), name="user-forgot-password"),
    path("user/auth/reset-password/", ResetPasswordView.as_view(), name="user-reset-password"),
    path("user/", include("user.urls")),
    path("products/", include("products.urls")),
    path("orders/", include("orders.urls")),
    path("shopping/", include("shopping.urls")),
]
