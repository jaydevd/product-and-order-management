from django.urls import path

from user.views import CityListView, PincodeListView, ProfileView, StateListView, UserAddressViewSet, UserViewSet

app_name = "user"

urlpatterns = [
    path("profile/", ProfileView.as_view(), name="user-profile"),
    path("addresses/", UserAddressViewSet.as_view({"get": "list", "post": "create"}), name="user-address-list"),
    path(
        "addresses/<uuid:address_id>/",
        UserAddressViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"}),
        name="user-address-detail",
    ),
    path("location/states/", StateListView.as_view(), name="state-list"),
    path("location/cities/", CityListView.as_view(), name="city-list"),
    path("location/pincodes/", PincodeListView.as_view(), name="pincode-list"),
    path("users/", UserViewSet.as_view({"get": "list"}), name="user-list"),
    path(
        "users/<uuid:user_id>/",
        UserViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"}),
        name="user-detail",
    ),
]
