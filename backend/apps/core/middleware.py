"""Middleware for request correlation IDs."""
import re
import logging
import uuid

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction

_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
logger = logging.getLogger(__name__)


class RequestIdMiddleware:
    """Attach a unique request_id to each request and echo it in X-Request-ID."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.META.get("HTTP_X_REQUEST_ID", "").strip()
        request_id = incoming if _SAFE_REQUEST_ID_RE.match(incoming) else str(uuid.uuid4())
        request.request_id = request_id
        response = self.get_response(request)
        response["X-Request-ID"] = request_id
        return response


class BroadcastDataChangesMiddleware:
    """Push a small invalidation event after a successful API write commits."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (
            request.path.startswith("/api/v1/")
            and request.method in {"POST", "PUT", "PATCH", "DELETE"}
            and 200 <= response.status_code < 300
        ):
            parts = request.path.strip("/").split("/")
            domain = parts[2] if len(parts) > 2 else "system"
            transaction.on_commit(lambda: self._broadcast(domain))
        return response

    @staticmethod
    def _broadcast(domain):
        try:
            layer = get_channel_layer()
            if layer is not None:
                async_to_sync(layer.group_send)(
                    "hospital-data-changes",
                    {"type": "data.changed", "domain": domain},
                )
        except Exception:
            # A transient realtime outage must not fail a saved clinical/business action.
            logger.exception("Could not publish realtime data-change notification.")
