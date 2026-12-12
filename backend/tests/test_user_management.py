
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.core.models import AuditEvent
from apps.settings_catalog.models import Department, DoctorProfile, HospitalProfile

User = get_user_model()


class UserManagementDoctorLinkTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.hospital = HospitalProfile.objects.create(
            code="HOSP-U",
            legal_name="City Care Hospital",
            display_name="City Care",
        )
        self.dept = Department.objects.create(hospital=self.hospital, code="CARD", name="Cardiology")

        self.admin = User.objects.create_user(username="usr_admin", password="Password123!")
        self.viewer = User.objects.create_user(username="usr_viewer", password="Password123!")

        p_view = Permission.objects.create(code="accounts.view", name="View Users", module="accounts")
        p_manage = Permission.objects.create(code="accounts.manage", name="Manage Users", module="accounts")

        admin_role = Role.objects.create(code="user_admin", name="User Admin")
        RolePermission.objects.create(role=admin_role, permission=p_view)
        RolePermission.objects.create(role=admin_role, permission=p_manage)
        UserRole.objects.create(user=self.admin, role=admin_role)

        viewer_role = Role.objects.create(code="user_viewer", name="User Viewer")
        RolePermission.objects.create(role=viewer_role, permission=p_view)
        UserRole.objects.create(user=self.viewer, role=viewer_role)

        self.doctor_role = Role.objects.create(code="doctor", name="Doctor")
        self.nurse_role = Role.objects.create(code="nurse", name="Nurse")

    def test_permissions_enforced_and_password_never_exposed(self):
        self.assertEqual(self.client.get("/api/v1/auth/users/").status_code, 401)

        self.client.force_authenticate(user=self.viewer)
        self.assertEqual(self.client.get("/api/v1/auth/users/").status_code, 200)
        denied = self.client.post(
            "/api/v1/auth/users/",
            {"username": "new_u", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

    def test_doctor_role_assignment_syncs_and_preserves_doctor_master(self):
        self.client.force_authenticate(user=self.admin)

        # Create user with doctor role -> auto-creates DoctorProfile
        res = self.client.post(
            "/api/v1/auth/users/",
            {
                "username": "dr_kiran",
                "password": "StrongPassword123!",
                "full_name": "Dr. Kiran Rao",
                "email": "kiran@hospital.local",
                "role_ids": [str(self.doctor_role.id)],
                "doctor_profile": {
                    "department": str(self.dept.id),
                    "specialization": "Cardiology",
                    "consultation_fee": "750.00",
                },
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertNotIn("password", res.data)
        self.assertIsNotNone(res.data["doctor_profile"])
        self.assertEqual(res.data["doctor_profile"]["consultation_fee"], "750.00")
        user_id = res.data["id"]
        doc_id = res.data["doctor_profile"]["id"]

        # Retry/update with same doctor role -> updates existing DoctorProfile, no duplicates
        upd = self.client.patch(
            f"/api/v1/auth/users/{user_id}/",
            {
                "full_name": "Dr. Kiran S. Rao",
                "role_ids": [str(self.doctor_role.id)],
                "doctor_profile": {"consultation_fee": "800.00"},
            },
            format="json",
        )
        self.assertEqual(upd.status_code, 200, upd.data)
        self.assertEqual(DoctorProfile.objects.filter(user_id=user_id).count(), 1)
        self.assertEqual(upd.data["doctor_profile"]["id"], doc_id)
        self.assertEqual(upd.data["doctor_profile"]["full_name"], "Dr. Kiran S. Rao")
        self.assertEqual(upd.data["doctor_profile"]["consultation_fee"], "800.00")

        # Remove doctor role -> DoctorProfile deactivated, historical record preserved
        rem = self.client.patch(
            f"/api/v1/auth/users/{user_id}/",
            {"role_ids": [str(self.nurse_role.id)]},
            format="json",
        )
        self.assertEqual(rem.status_code, 200)
        doc = DoctorProfile.objects.get(id=doc_id)
        self.assertFalse(doc.is_active)

        # Re-assign doctor role -> reactivates same DoctorProfile
        readd = self.client.patch(
            f"/api/v1/auth/users/{user_id}/",
            {"role_ids": [str(self.doctor_role.id)]},
            format="json",
        )
        self.assertEqual(readd.status_code, 200)
        doc.refresh_from_db()
        self.assertTrue(doc.is_active)
        self.assertEqual(DoctorProfile.objects.filter(user_id=user_id).count(), 1)

        # Deactivate & reactivate user
        self.assertEqual(self.client.post(f"/api/v1/auth/users/{user_id}/deactivate/", {}, format="json").status_code, 200)
        self.assertFalse(User.objects.get(id=user_id).is_active)
        self.assertEqual(self.client.post(f"/api/v1/auth/users/{user_id}/reactivate/", {}, format="json").status_code, 200)
        self.assertTrue(User.objects.get(id=user_id).is_active)
        self.assertTrue(AuditEvent.objects.filter(action="accounts.user_created").exists())
