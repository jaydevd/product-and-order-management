from datetime import datetime, timezone as dt_timezone

from django.conf import settings
from django.utils import timezone

from common.emailing import send_templated_email
from orders.models import OrderStatus


ORDER_STATUS_EMAIL_CONTENT = {
    OrderStatus.CONFIRMED: {
        "subject": "Your order has been confirmed",
        "headline": "Order confirmed",
        "message": "We have confirmed your order and started preparing it for the next step.",
        "accent_color": "#14532d",
        "badge_background": "#dcfce7",
        "badge_color": "#166534",
    },
    OrderStatus.DELIVERED: {
        "subject": "Your order has been delivered",
        "headline": "Order delivered",
        "message": "Your order has been marked as delivered. We hope everything arrived just right.",
        "accent_color": "#1d4ed8",
        "badge_background": "#dbeafe",
        "badge_color": "#1d4ed8",
    },
    OrderStatus.CANCELLED: {
        "subject": "Your order has been cancelled",
        "headline": "Order cancelled",
        "message": "Your order has been cancelled successfully. If this was unexpected, please contact support.",
        "accent_color": "#b91c1c",
        "badge_background": "#fee2e2",
        "badge_color": "#b91c1c",
    },
}


def _humanize_unix_timestamp(timestamp):
    if not timestamp:
        return "Not available"
    dt = datetime.fromtimestamp(int(timestamp), tz=dt_timezone.utc)
    localized = timezone.localtime(dt)
    return localized.strftime("%B %d, %Y at %I:%M %p %Z")


def _get_timeline_timestamp(order, status_value):
    for entry in reversed(order.status_timeline or []):
        if entry.get("status") == status_value:
            return entry.get("timestamp")
    return None


def send_order_status_email(order):
    email_content = ORDER_STATUS_EMAIL_CONTENT.get(order.status)
    if not email_content or not getattr(order.user, "email", None):
        return None

    items = order.items.filter(is_deleted=False).order_by("created_at")
    confirmed_timestamp = _get_timeline_timestamp(order, OrderStatus.CONFIRMED)

    context = {
        "user": order.user,
        "order": order,
        "items": items,
        "status_label": order.get_status_display(),
        "order_date": _humanize_unix_timestamp(order.created_at),
        "confirmed_date": _humanize_unix_timestamp(confirmed_timestamp),
        "current_status_date": _humanize_unix_timestamp(_get_timeline_timestamp(order, order.status)),
        "support_email": settings.DEFAULT_FROM_EMAIL,
        **email_content,
    }

    return send_templated_email(
        subject=email_content["subject"],
        recipient_list=[order.user.email],
        template_name="orders/emails/order_status_update.html",
        context=context,
    )
