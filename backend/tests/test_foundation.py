"""Foundation tests: health, auth, permissions, audit, and structured errors."""
from django.test import override_settings
from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase
from rest_framework.views import APIView

from apps.accounts.models import Permission, Role, RolePermission, User, UserRole
from apps.core.exceptions import ConflictError
from apps.core.models import AuditEvent
from apps.core.permissions import HasCRMPermission


class _ProtectedPermissionView(APIView):
    permission_classes = [HasCRMPermission]
    required_permission = "patients.view"

    def get(self, request):
        return Response({"ok": True})


class _ConflictView(APIView):
    permission_classes = [HasCRMPermission]
    allow_authenticated_without_permission = True

    def post(self, request):
        raise ConflictError("Already finalized.")


urlpatterns = [
    path("api/v1/test-protected/", _ProtectedPermissionView.as_view(), name="test-protected"),
    path("api/v1/test-conflict/", _ConflictView.as_view(), name="test-conflict"),
]

# Include root URLs for test client
from config.urls import urlpatterns as root_urlpatterns  # noqa: E402

urlpatterns = root_urlpatterns + urlpatterns


class HealthCheckTests(APITestCase):
    def test_health_endpoint_returns_ok_and_request_id(self):
        response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["status"], "ok")
        self.assertEqual(response.json()["database"], "ok")
        self.assertEqual(response.json()["api_version"], "v1")
        self.assertTrue(response.headers.get("X-Request-ID"))


class AuthAndErrorEnvelopeTests(APITestCase):
    def setUp(self):
        self.password = "StrongPass!234"
        self.user = User.objects.create_user(
            username="staff_user",
            email="staff@example.org",
            full_name="Staff User",
            password=self.password,
        )
        self.perm = Permission.objects.create(
            code="patients.view",
            name="View Patients",
            module="patients",
        )
        self.role = Role.objects.create(code="receptionist", name="Receptionist")
        RolePermission.objects.create(role=self.role, permission=self.perm)
        self.user_role = UserRole.objects.create(user=self.user, role=self.role)

    def test_unauthenticated_protected_endpoint_returns_401_structured_error(self):
        response = self.client.get("/api/v1/auth/me/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        body = response.json()
        self.assertIn("error", body)
        self.assertEqual(body["error"]["code"], "not_authenticated")
        self.assertTrue(body["error"]["request_id"])

    def test_login_validation_error_returns_400(self):
        response = self.client.post("/api/v1/auth/login/", data={}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        body = response.json()
        self.assertEqual(body["error"]["code"], "validation_error")
        self.assertIn("username", body["error"]["details"])

    def test_login_invalid_credentials_returns_401_and_audits(self):
        response = self.client.post(
            "/api/v1/auth/login/",
            data={"username": "staff_user", "password": "wrong-password"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertTrue(AuditEvent.objects.filter(action="auth.login_failed").exists())

    def test_login_me_and_logout_flow(self):
        csrf_resp = self.client.get("/api/v1/auth/csrf/")
        self.assertEqual(csrf_resp.status_code, status.HTTP_200_OK)
        self.assertIn("csrftoken", csrf_resp.cookies)

        login_resp = self.client.post(
            "/api/v1/auth/login/",
            data={"username": "staff_user", "password": self.password},
            format="json",
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        data = login_resp.json()
        self.assertEqual(data["username"], "staff_user")
        self.assertEqual(data["roles"], ["receptionist"])
        self.assertEqual(data["permissions"], ["patients.view"])
        self.assertTrue(AuditEvent.objects.filter(action="auth.login", actor=self.user).exists())

        me_resp = self.client.get("/api/v1/auth/me/")
        self.assertEqual(me_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(me_resp.json()["id"], str(self.user.id))

        logout_resp = self.client.post("/api/v1/auth/logout/")
        self.assertEqual(logout_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(AuditEvent.objects.filter(action="auth.logout", actor=self.user).exists())

        after_resp = self.client.get("/api/v1/auth/me/")
        self.assertEqual(after_resp.status_code, status.HTTP_401_UNAUTHORIZED)


@override_settings(ROOT_URLCONF="tests.test_foundation")
class PermissionAndConflictTests(APITestCase):
    def setUp(self):
        self.password = "StrongPass!234"
        self.user = User.objects.create_user(username="nurse1", password=self.password)
        self.perm = Permission.objects.create(code="patients.view", name="View Patients", module="patients")
        self.role = Role.objects.create(code="nurse", name="Nurse")
        RolePermission.objects.create(role=self.role, permission=self.perm)

    def test_permission_denied_without_role(self):
        self.client.force_login(self.user)
        response = self.client.get("/api/v1/test-protected/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.json()["error"]["code"], "permission_denied")

    def test_permission_granted_with_active_role(self):
        user_role = UserRole.objects.create(user=self.user, role=self.role, is_active=True)
        self.client.force_login(self.user)
        response = self.client.get("/api/v1/test-protected/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Deactivating user_role revokes access
        user_role.is_active = False
        user_role.save(update_fields=["is_active"])
        denied = self.client.get("/api/v1/test-protected/")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

    def test_conflict_error_returns_409_envelope(self):
        self.client.force_login(self.user)
        response = self.client.post("/api/v1/test-conflict/")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.json()["error"]["code"], "conflict")
