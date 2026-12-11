"""Tests for System Settings module."""
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Permission, Role, RolePermission, User, UserRole
from apps.patients.services import get_inactivity_threshold_years
from apps.settings_catalog.models import Department, HospitalProfile


class SystemSettingsTests(APITestCase):
    def setUp(self):
        self.admin_user = User.objects.create_user(username="cfg_admin", password="StrongPassword!123")
        self.viewer_user = User.objects.create_user(username="cfg_viewer", password="StrongPassword!123")

        self.perm_view = Permission.objects.create(code="settings.view", name="View Settings", module="settings")
        self.perm_manage = Permission.objects.create(code="settings.manage", name="Manage Settings", module="settings")

        admin_role = Role.objects.create(code="settings_admin", name="Settings Admin")
        RolePermission.objects.create(role=admin_role, permission=self.perm_view)
        RolePermission.objects.create(role=admin_role, permission=self.perm_manage)
        UserRole.objects.create(user=self.admin_user, role=admin_role)

        viewer_role = Role.objects.create(code="settings_viewer", name="Settings Viewer")
        RolePermission.objects.create(role=viewer_role, permission=self.perm_view)
        UserRole.objects.create(user=self.viewer_user, role=viewer_role)

    def test_unauthenticated_denied(self):
        self.assertEqual(self.client.get("/api/v1/settings/hospitals/").status_code, status.HTTP_401_UNAUTHORIZED)

    def test_role_gated_access(self):
        self.client.force_login(self.viewer_user)
        self.assertEqual(self.client.get("/api/v1/settings/hospitals/").status_code, status.HTTP_200_OK)
        create_resp = self.client.post(
            "/api/v1/settings/hospitals/",
            data={"code": "H1", "legal_name": "City Hospital", "display_name": "City Hospital"},
            format="json",
        )
        self.assertEqual(create_resp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get("/api/v1/settings/audit/").status_code, status.HTTP_403_FORBIDDEN)

    def test_crud_validation_delete_protection_and_audit(self):
        self.client.force_login(self.admin_user)

        # Create hospital with custom inactivity threshold = 3
        h_resp = self.client.post(
            "/api/v1/settings/hospitals/",
            data={
                "code": "MAIN",
                "legal_name": "Care General Hospital Pvt Ltd",
                "display_name": "Care General Hospital",
                "currency": "INR",
                "patient_inactivity_years": 3,
            },
            format="json",
        )
        self.assertEqual(h_resp.status_code, status.HTTP_201_CREATED)
        hospital_id = h_resp.json()["id"]

        # Downstream integration: patients service reads configured threshold
        self.assertEqual(get_inactivity_threshold_years(), 3)

        # Create department, doctor, tax code, service, ward, bed, payment method, sequence, status
        dept_id = self.client.post(
            "/api/v1/settings/departments/",
            data={"hospital": hospital_id, "code": "CARD", "name": "Cardiology"},
            format="json",
        ).json()["id"]

        doc_resp = self.client.post(
            "/api/v1/settings/doctors/",
            data={
                "department": dept_id,
                "staff_code": "DOC-01",
                "full_name": "Dr. Anita Sen",
                "specialization": "Cardiologist",
                "consultation_fee": "800.00",
            },
            format="json",
        )
        self.assertEqual(doc_resp.status_code, status.HTTP_201_CREATED)

        # Negative fee rejected
        bad_tax = self.client.post(
            "/api/v1/settings/tax-codes/",
            data={"code": "BAD", "name": "Bad Tax", "rate_percent": "150.00"},
            format="json",
        )
        self.assertEqual(bad_tax.status_code, status.HTTP_400_BAD_REQUEST)

        tax_id = self.client.post(
            "/api/v1/settings/tax-codes/",
            data={"code": "GST5", "name": "GST 5%", "rate_percent": "5.00"},
            format="json",
        ).json()["id"]

        svc_resp = self.client.post(
            "/api/v1/settings/services/",
            data={
                "code": "CONS-OPD",
                "name": "OPD Consultation",
                "category": "consultation",
                "base_fee": "500.00",
                "tax_code": tax_id,
            },
            format="json",
        )
        self.assertEqual(svc_resp.status_code, status.HTTP_201_CREATED)

        # Hard delete blocked -> 409 Conflict; deactivate works
        del_resp = self.client.delete(f"/api/v1/settings/departments/{dept_id}/")
        self.assertEqual(del_resp.status_code, status.HTTP_409_CONFLICT)

        deact_resp = self.client.post(f"/api/v1/settings/departments/{dept_id}/deactivate/")
        self.assertEqual(deact_resp.status_code, status.HTTP_200_OK)
        self.assertFalse(Department.objects.get(id=dept_id).is_active)

        act_resp = self.client.post(f"/api/v1/settings/departments/{dept_id}/activate/")
        self.assertEqual(act_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(HospitalProfile.objects.filter(id=hospital_id).exists())

        # Audit history populated
        audit_resp = self.client.get("/api/v1/settings/audit/")
        self.assertEqual(audit_resp.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(audit_resp.json()["count"], 5)
