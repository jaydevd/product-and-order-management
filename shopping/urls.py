from django.urls import path

from shopping.views import CartItemDetailView, CartView, WishlistItemDetailView, WishlistView


app_name = "shopping"

urlpatterns = [
    path("cart/", CartView.as_view(), name="cart"),
    path("cart/<uuid:product_id>/", CartItemDetailView.as_view(), name="cart-item-detail"),
    path("wishlist/", WishlistView.as_view(), name="wishlist"),
    path("wishlist/<uuid:product_id>/", WishlistItemDetailView.as_view(), name="wishlist-item-detail"),
]

