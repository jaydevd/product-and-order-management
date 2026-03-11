from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.exceptions import ErrorDetail
from rest_framework.response import Response
from rest_framework.views import exception_handler


def normalize_errors(error_detail):
    if isinstance(error_detail, dict):
        return {key: normalize_errors(value) for key, value in error_detail.items()}
    if isinstance(error_detail, list):
        return [normalize_errors(item) for item in error_detail]
    if isinstance(error_detail, ErrorDetail):
        return str(error_detail)
    return error_detail


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)

    if isinstance(exc, DjangoValidationError):
        detail = getattr(exc, "message_dict", None) or getattr(exc, "messages", None) or {"detail": str(exc)}
        return Response(
            {
                "status": status.HTTP_400_BAD_REQUEST,
                "data": None,
                "message": "Validation error. Please check your input.",
                "errors": normalize_errors(detail),
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if response is None:
        return Response(
            {
                "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "data": None,
                "message": "An unexpected error occurred.",
                "errors": {"detail": "Internal server error."},
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    errors = normalize_errors(response.data)
    message = "Validation error. Please check your input."

    if response.status_code == status.HTTP_401_UNAUTHORIZED:
        message = "Authentication credentials were not provided or are invalid."
    elif response.status_code == status.HTTP_403_FORBIDDEN:
        message = "You do not have permission to perform this action."
    elif response.status_code == status.HTTP_404_NOT_FOUND:
        message = "The requested resource was not found."
    elif response.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
        message = "An unexpected error occurred."

    response.data = {
        "status": response.status_code,
        "data": None,
        "message": message,
        "errors": errors,
    }
    return response
