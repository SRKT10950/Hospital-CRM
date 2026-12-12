"""Authentication API views."""
from django.db.models import Q
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.accounts.serializers import (
    LoginSerializer,
    RoleSerializer,
    UserAdminSerializer,
    UserCreateSerializer,
    UserProfileSerializer,
    UserUpdateSerializer,
)
from apps.accounts.services import (
    authenticate_and_login,
    create_user_with_roles,
    logout_user,
    set_user_active_state,
    update_user_with_roles,
)
from apps.core.permissions import HasCRMPermission


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfTokenView(APIView):
    """Issue a CSRF cookie for SPA clients."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"detail": "CSRF cookie set.", "csrfToken": get_token(request)}, status=status.HTTP_200_OK)


class LoginView(APIView):
    """Authenticate a staff user and start a session."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate_and_login(
            request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        return Response(UserProfileSerializer(user).data, status=status.HTTP_200_OK)


class LogoutView(APIView):
    """End the current authenticated session."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout_user(request)
        return Response({"detail": "Logged out."}, status=status.HTTP_200_OK)


class CurrentUserView(APIView):
    """Return the authenticated user's profile, roles, and permissions."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserProfileSerializer(request.user).data, status=status.HTTP_200_OK)


class RoleListView(generics.ListAPIView):
    """List active CRM roles for user assignment."""

    permission_classes = [HasCRMPermission]
    required_permission = ["accounts.view", "accounts.manage"]
    serializer_class = RoleSerializer

    def get_queryset(self):
        return Role.objects.filter(is_active=True).order_by("name")


class UserManagementViewSet(viewsets.ModelViewSet):
    """Create, edit, deactivate, reactivate users and manage role / Doctor Master linking."""

    permission_classes = [HasCRMPermission]
    permission_map = {
        "list": ["accounts.view", "accounts.manage"],
        "retrieve": ["accounts.view", "accounts.manage"],
        "create": "accounts.manage",
        "update": "accounts.manage",
        "partial_update": "accounts.manage",
        "deactivate": "accounts.manage",
        "reactivate": "accounts.manage",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = (
            User.objects.select_related("doctor_profile", "doctor_profile__department")
            .prefetch_related("user_roles__role")
            .order_by("username")
        )
        is_active = self.request.query_params.get("is_active")
        if is_active in ("true", "false"):
            qs = qs.filter(is_active=(is_active == "true"))
        search = (self.request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(username__icontains=search) | Q(full_name__icontains=search) | Q(email__icontains=search)
            )
        return qs

    def get_serializer_class(self):
        if self.action == "create":
            return UserCreateSerializer
        if self.action in ("update", "partial_update"):
            return UserUpdateSerializer
        return UserAdminSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = create_user_with_roles(
            username=data["username"],
            password=data["password"],
            full_name=data.get("full_name", ""),
            email=data.get("email"),
            role_ids=data.get("role_ids", []),
            doctor_profile_data=data.get("doctor_profile"),
            actor=request.user,
            request=request,
        )
        return Response(UserAdminSerializer(user).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_user_with_roles(
            user_id=instance.id,
            validated_data=serializer.validated_data,
            actor=request.user,
            request=request,
        )
        return Response(UserAdminSerializer(updated).data)

    @action(detail=True, methods=["post"], url_path="deactivate")
    def deactivate(self, request, pk=None):
        user = set_user_active_state(user_id=self.get_object().id, active=False, actor=request.user, request=request)
        return Response(UserAdminSerializer(user).data)

    @action(detail=True, methods=["post"], url_path="reactivate")
    def reactivate(self, request, pk=None):
        user = set_user_active_state(user_id=self.get_object().id, active=True, actor=request.user, request=request)
        return Response(UserAdminSerializer(user).data)
