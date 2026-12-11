"""Structured API exception handling."""
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


class ConflictError(APIException):
    """409 Conflict for state transition or concurrency conflicts."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "The request conflicts with the current resource state."
    default_code = "conflict"


_STATUS_CODE_MAP = {
    400: "validation_error",
    401: "unauthenticated",
    403: "permission_denied",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    429: "rate_limited",
}


def _summarize_dict_errors(raw_detail: dict) -> str:
    parts = []
    for key, val in raw_detail.items():
        if isinstance(val, (list, tuple)) and val:
            msg = str(val[0])
        elif isinstance(val, dict):
            msg = _summarize_dict_errors(val)
        else:
            msg = str(val)
        if key in ("non_field_errors", "__all__"):
            parts.append(msg)
        else:
            label = str(key).replace("_", " ").capitalize()
            parts.append(f"{label}: {msg}")
    return " | ".join(parts) if parts else "Validation failed."


def custom_exception_handler(exc, context):
    """Wrap DRF error responses in a consistent structured JSON envelope."""
    response = exception_handler(exc, context)
    if response is None:
        return None

    request = context.get("request")
    request_id = getattr(request, "request_id", "") if request is not None else ""

    default_code = _STATUS_CODE_MAP.get(response.status_code, "error")
    raw_detail = response.data

    if isinstance(raw_detail, dict) and "detail" in raw_detail:
        message = str(raw_detail["detail"])
        code = getattr(raw_detail["detail"], "code", default_code) or default_code
        details = {k: v for k, v in raw_detail.items() if k != "detail"} or None
    elif isinstance(raw_detail, dict):
        message = _summarize_dict_errors(raw_detail)
        code = default_code
        details = raw_detail
    elif isinstance(raw_detail, list):
        message = str(raw_detail[0]) if raw_detail else "Request failed."
        code = default_code
        details = raw_detail
    else:
        message = str(raw_detail)
        code = default_code
        details = None

    response.data = {
        "error": {
            "code": str(code),
            "message": message,
            "details": details,
            "request_id": request_id,
        }
    }
    return response
