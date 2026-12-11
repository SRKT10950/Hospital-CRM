"""Authentication service layer."""
from django.contrib.auth import authenticate, login, logout
from rest_framework import status
from rest_framework.exceptions import APIException

from apps.accounts.models import User
from apps.core.audit import record_audit_event


class InvalidCredentialsError(APIException):
    status_code = status.HTTP_401_UNAUTHORIZED
    default_detail = "Invalid username or password."
    default_code = "authentication_failed"


def authenticate_and_login(request, *, username: str, password: str) -> User:
    """Authenticate credentials, create session, and record an audit event."""
    user = authenticate(request=request, username=username, password=password)
    if user is None:
        record_audit_event(
            action="auth.login_failed",
            resource_type="user",
            resource_id="",
            request=request,
            changed_fields={"username": username},
        )
        raise InvalidCredentialsError()

    if not user.is_active:
        raise InvalidCredentialsError("User account is inactive.")

    login(request, user)
    record_audit_event(
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
        actor=user,
        request=request,
    )
    return user


def logout_user(request) -> None:
    """Record logout audit event and clear the session."""
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        record_audit_event(
            action="auth.logout",
            resource_type="user",
            resource_id=str(user.id),
            actor=user,
            request=request,
        )
    logout(request)
