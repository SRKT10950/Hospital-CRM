"""Tests for Receptionist Portal module."""
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Permission, Role, RolePermission, User, UserRole
from apps.core.models import AuditEvent
from apps.patients.models import Patient
from apps.settings_catalog.models import Department, DoctorProfile, HospitalProfile


class ReceptionistPortalTests(APITestCase):
    def setUp(self):
        self.receptionist = User.objects.create_user(username="rec1", password="StrongPassword!123")
        self.viewer = User.objects.create_user(username="rec_viewer", password="StrongPassword!123")

        self.perm_view = Permission.objects.create(code="reception.view", name="View Reception", module="reception")
        self.perm_manage = Permission.objects.create(code="reception.manage", name="Manage Reception", module="reception")

        rec_role = Role.objects.create(code="receptionist", name="Receptionist")
        RolePermission.objects.create(role=rec_role, permission=self.perm_view)
        RolePermission.objects.create(role=rec_role, permission=self.perm_manage)
        UserRole.objects.create(user=self.receptionist, role=rec_role)

        view_role = Role.objects.create(code="rec_viewer_role", name="Reception Viewer")
        RolePermission.objects.create(role=view_role, permission=self.perm_view)
        UserRole.objects.create(user=self.viewer, role=view_role)

        self.hospital = HospitalProfile.objects.create(
            code="MAIN",
            legal_name="Care Hospital",
            display_name="Care Hospital",
        )
        self.dept = Department.objects.create(hospital=self.hospital, code="GEN", name="General Medicine")
        self.doctor = DoctorProfile.objects.create(
            department=self.dept,
            staff_code="DR-101",
            full_name="Dr. Meera Iyer",
        )
        self.patient = Patient.objects.create(mrn="MRN-R1", legal_name="Arjun Mehta", age=42)
        self.patient2 = Patient.objects.create(mrn="MRN-R2", legal_name="Neha Kapoor", age=29)

    def test_unauthenticated_and_permission_boundaries(self):
        self.assertEqual(self.client.get("/api/v1/reception/queue/").status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get("/api/v1/reception/queue/").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get("/api/v1/reception/queue/summary/").status_code, status.HTTP_200_OK)
        denied = self.client.post(
            "/api/v1/reception/visits/check-in/",
            data={"patient": str(self.patient.id), "department": str(self.dept.id)},
            format="json",
        )
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

    def test_appointment_checkin_duplicate_guard_and_last_visit_update(self):
        self.client.force_login(self.receptionist)

        # Create appointment
        appt_resp = self.client.post(
            "/api/v1/reception/appointments/",
            data={
                "patient": str(self.patient.id),
                "department": str(self.dept.id),
                "doctor": str(self.doctor.id),
                "scheduled_at": timezone.now().isoformat(),
                "source": "phone",
            },
            format="json",
        )
        self.assertEqual(appt_resp.status_code, status.HTTP_201_CREATED)
        appt_id = appt_resp.json()["id"]
        self.assertTrue(AuditEvent.objects.filter(action="reception.appointment_created", resource_id=appt_id).exists())

        # Check in from appointment -> Token #1 & updates patient.last_visit_date
        checkin_resp = self.client.post(
            f"/api/v1/reception/appointments/{appt_id}/check-in/",
            data={"visit_type": "opd"},
            format="json",
        )
        self.assertEqual(checkin_resp.status_code, status.HTTP_201_CREATED)
        visit_data = checkin_resp.json()
        self.assertEqual(visit_data["token_number"], 1)
        self.assertEqual(visit_data["status"], "checked_in")
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.last_visit_date, timezone.localdate())
        self.assertTrue(AuditEvent.objects.filter(action="reception.checked_in", resource_id=visit_data["id"]).exists())

        # Re-checking in same appointment rejected (409)
        dup_appt = self.client.post(
            f"/api/v1/reception/appointments/{appt_id}/check-in/",
            data={"visit_type": "opd"},
            format="json",
        )
        self.assertEqual(dup_appt.status_code, status.HTTP_409_CONFLICT)

        # Duplicate walk-in check-in for same patient/dept/day rejected (409)
        dup_walkin = self.client.post(
            "/api/v1/reception/visits/check-in/",
            data={"patient": str(self.patient.id), "department": str(self.dept.id)},
            format="json",
        )
        self.assertEqual(dup_walkin.status_code, status.HTTP_409_CONFLICT)

        # Walk-in check-in for second patient -> Token #2
        p2_checkin = self.client.post(
            "/api/v1/reception/visits/check-in/",
            data={"patient": str(self.patient2.id), "department": str(self.dept.id)},
            format="json",
        )
        self.assertEqual(p2_checkin.status_code, status.HTTP_201_CREATED)
        self.assertEqual(p2_checkin.json()["token_number"], 2)

        # Queue summary reflects counts
        summary = self.client.get("/api/v1/reception/queue/summary/").json()
        self.assertEqual(summary["counts"]["total"], 2)
        self.assertEqual(summary["counts"]["checked_in"], 2)

    def test_cancellation_requires_reason_and_blocks_invalid_transitions(self):
        self.client.force_login(self.receptionist)

        visit = self.client.post(
            "/api/v1/reception/visits/check-in/",
            data={"patient": str(self.patient.id), "department": str(self.dept.id)},
            format="json",
        ).json()

        # Blank reason -> 400
        bad_cancel = self.client.post(
            f"/api/v1/reception/visits/{visit['id']}/cancel/",
            data={"reason": "   "},
            format="json",
        )
        self.assertEqual(bad_cancel.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid cancel -> 200
        ok_cancel = self.client.post(
            f"/api/v1/reception/visits/{visit['id']}/cancel/",
            data={"reason": "Patient left before consultation"},
            format="json",
        )
        self.assertEqual(ok_cancel.status_code, status.HTTP_200_OK)
        self.assertEqual(ok_cancel.json()["status"], "cancelled")

        # Cancel again -> 409
        again = self.client.post(
            f"/api/v1/reception/visits/{visit['id']}/cancel/",
            data={"reason": "Duplicate"},
            format="json",
        )
        self.assertEqual(again.status_code, status.HTTP_409_CONFLICT)
