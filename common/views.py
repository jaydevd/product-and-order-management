from uuid import uuid4

from django.conf import settings
from django.core.cache import cache
from django.db import connections
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from common.responses import success_response
from common.swagger import build_success_envelope_serializer, openapi_example, response_with_examples


class ResponseEnvelopeMixin:
    """Helpers for consistent success responses in views and viewsets."""

    list_message = "Resources retrieved successfully."
    retrieve_message = "Resource retrieved successfully."
    create_message = "Resource created successfully."
    update_message = "Resource updated successfully."
    delete_message = "Resource deleted successfully."

    def paginated_response(self, paginator, data, message=None):
        return success_response(message or self.list_message, data=paginator.get_paginated_payload(data))

    def success(self, *, data=None, message=None, status_code=200):
        return success_response(message or self.retrieve_message, data=data, status_code=status_code)


health_check_data_serializer = inline_serializer(
    name="HealthCheckData",
    fields={
        "service": serializers.CharField(),
        "database": serializers.CharField(),
        "redis": serializers.CharField(),
    },
)

health_check_response_serializer = build_success_envelope_serializer(
    name="HealthCheckResponseEnvelope",
    data_serializer=health_check_data_serializer,
)

health_check_success_example = openapi_example(
    "HealthCheckSuccess",
    {
        "status": 200,
        "message": "Health check passed.",
        "data": {
            "service": "ok",
            "database": "ok",
            "redis": "ok",
        },
    },
    "All readiness checks passed.",
    status_codes=["200"],
)

health_check_failure_example = openapi_example(
    "HealthCheckFailure",
    {
        "status": 503,
        "message": "Health check failed.",
        "data": {
            "service": "degraded",
            "database": "ok",
            "redis": "unavailable",
        },
    },
    "A dependency readiness check failed.",
    status_codes=["503"],
)

health_check_redis_disabled_example = openapi_example(
    "HealthCheckRedisDisabled",
    {
        "status": 200,
        "message": "Health check passed.",
        "data": {
            "service": "ok",
            "database": "ok",
            "redis": "disabled",
        },
    },
    "Redis is disabled by configuration and is not required for readiness.",
    status_codes=["200"],
)


class HealthCheckView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=["Health"],
        summary="Readiness health check",
        description="Checks whether the API process, database, and Redis cache are available.",
        responses={
            200: response_with_examples(
                health_check_response_serializer,
                "Health check passed.",
                health_check_success_example,
                health_check_redis_disabled_example,
            ),
            503: response_with_examples(
                health_check_response_serializer,
                "Health check failed.",
                health_check_failure_example,
            ),
        },
    )
    def get(self, request):
        database_status = "ok"
        redis_enabled = getattr(settings, "REDIS_ENABLED", True)
        redis_status = "ok" if redis_enabled else "disabled"

        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception:
            database_status = "unavailable"

        if redis_enabled:
            try:
                cache_key = f"health-check:{uuid4()}"
                cache.set(cache_key, "ok", timeout=5)
                cache_value = cache.get(cache_key)
                cache.delete(cache_key)
                if cache_value != "ok":
                    raise RuntimeError("Redis cache returned an unexpected health-check value.")
            except Exception:
                redis_status = "unavailable"

        dependencies_healthy = database_status == "ok" and (not redis_enabled or redis_status == "ok")
        payload = {
            "service": "ok" if dependencies_healthy else "degraded",
            "database": database_status,
            "redis": redis_status,
        }

        return success_response(
            "Health check passed." if dependencies_healthy else "Health check failed.",
            data=payload,
            status_code=status.HTTP_200_OK if dependencies_healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        )
