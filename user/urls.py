from django.urls import path

from user.views import UserViewSet, ProfileView

app_name = "user"

urlpatterns = [
    path("profile/", ProfileView.as_view(), name="user-profile"),
    path("users/", UserViewSet.as_view({"get": "list"}), name="user-list"),
    path(
        "users/<uuid:user_id>/",
        UserViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"}),
        name="user-detail",
    ),
]
