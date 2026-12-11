"""Role/permission primitives for DRF views."""
from rest_framework.permissions import BasePermission


class HasCRMPermission(BasePermission):
    """Check `required_permission` (or `permission_map[action]`) on the view against the user's CRM permissions."""

    message = "You do not have permission to perform this action."

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False

        required = getattr(view, "required_permission", None)
        if required is None:
            permission_map = getattr(view, "permission_map", None) or {}
            action = getattr(view, "action", None) or request.method.lower()
            required = permission_map.get(action)

        if not required:
            return bool(getattr(view, "allow_authenticated_without_permission", False))

        if isinstance(required, (list, tuple, set)):
            return any(user.has_crm_permission(code) for code in required)
        return user.has_crm_permission(required)

    @classmethod
    def for_code(cls, permission_code: str):
        """Return a dynamically bound permission class for a specific permission code."""

        class _BoundCRMPermission(cls):
            def has_permission(self, request, view) -> bool:
                user = getattr(request, "user", None)
                if not user or not user.is_authenticated:
                    return False
                return user.has_crm_permission(permission_code)

        _BoundCRMPermission.__name__ = f"HasCRMPermission_{permission_code}"
        return _BoundCRMPermission
