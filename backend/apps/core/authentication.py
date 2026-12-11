"""DRF authentication classes."""
from rest_framework.authentication import SessionAuthentication


class SessionAuthenticationWith401(SessionAuthentication):
    """SessionAuthentication that returns 401 Unauthorized (not 403) for unauthenticated requests."""

    def authenticate_header(self, request) -> str:
        return 'Session realm="api"'
