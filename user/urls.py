from django.urls import path

from user.views import UserViewSet


app_name = "user"

urlpatterns = [
    path("users/", UserViewSet.as_view({"get": "list"}), name="user-list"),
    path(
        "users/<uuid:user_id>/",
        UserViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"}),
        name="user-detail",
    ),
]
