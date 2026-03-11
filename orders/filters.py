import django_filters

from orders.models import Order


class OrderFilter(django_filters.FilterSet):
    status = django_filters.CharFilter(field_name="status")
    from_date = django_filters.NumberFilter(field_name="created_at", lookup_expr="gte")
    to_date = django_filters.NumberFilter(field_name="created_at", lookup_expr="lte")
    user = django_filters.UUIDFilter(field_name="user__id")

    class Meta:
        model = Order
        fields = ("status", "from_date", "to_date", "user")
