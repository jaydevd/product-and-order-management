from django.urls import path

from payments.views import (
    PaymentCheckoutView,
    PaymentConfirmView,
    PaymentOrderDetailView,
    PaymentRefundView,
    RazorpayWebhookView,
)


app_name = "payments"

urlpatterns = [
    path("orders/<uuid:order_id>/", PaymentOrderDetailView.as_view(), name="payment-order-detail"),
    path("orders/<uuid:order_id>/checkout/", PaymentCheckoutView.as_view(), name="payment-order-checkout"),
    path("orders/<uuid:order_id>/confirm/", PaymentConfirmView.as_view(), name="payment-order-confirm"),
    path("orders/<uuid:order_id>/refund/", PaymentRefundView.as_view(), name="payment-order-refund"),
    path("webhooks/razorpay/", RazorpayWebhookView.as_view(), name="razorpay-webhook"),
]
