from common.responses import success_response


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
