"""Tests for Doctor Portal module: assignment isolation, delegation, dashboard, and follow-ups."""
from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Permission, Role, RolePermission, User, UserRole
from apps.core.models import AuditEvent
from apps.doctor_portal.models import DoctorDelegation
from apps.opd.services import finalize_encounter, start_encounter_from_visit, update_draft_encounter
from apps.patients.models import Patient
from apps.reception.services import check_in_visit
from apps.settings_catalog.models import Department, DoctorProfile, HospitalProfile


class DoctorPortalTests(APITestCase):
    def setUp(self):
        self.doc1_user = User.objects.create_user(username="dr_alpha", password="StrongPassword!123")
        self.doc2_user = User.objects.create_user(username="dr_beta", password="StrongPassword!123")

        perm_doc_view = Permission.objects.create(code="doctor.view", name="View Doctor Portal", module="doctor")
        perm_opd_view = Permission.objects.create(code="opd.view", name="View OPD", module="opd")
        perm_opd_manage = Permission.objects.create(code="opd.manage", name="Manage OPD", module="opd")

        doc_role = Role.objects.create(code="doctor", name="Doctor")
        for p in (perm_doc_view, perm_opd_view, perm_opd_manage):
            RolePermission.objects.create(role=doc_role, permission=p)
        UserRole.objects.create(user=self.doc1_user, role=doc_role)
        UserRole.objects.create(user=self.doc2_user, role=doc_role)

        self.hospital = HospitalProfile.objects.create(
            code="MAIN",
            legal_name="Care Hospital",
            display_name="Care Hospital",
        )
        self.dept = Department.objects.create(hospital=self.hospital, code="MED", name="Medicine")
        self.doc1 = DoctorProfile.objects.create(
            user=self.doc1_user,
            department=self.dept,
            staff_code="D-A",
            full_name="Dr. Alpha",
        )
        self.doc2 = DoctorProfile.objects.create(
            user=self.doc2_user,
            department=self.dept,
            staff_code="D-B",
            full_name="Dr. Beta",
        )

        self.p1 = Patient.objects.create(mrn="MRN-DP1", legal_name="Patient One", age=30)
        self.p2 = Patient.objects.create(mrn="MRN-DP2", legal_name="Patient Two", age=45)

        self.v1 = check_in_visit(
            patient_id=self.p1.id,
            department_id=self.dept.id,
            assigned_doctor_id=self.doc1.id,
            actor=self.doc1_user,
        )
        self.v2 = check_in_visit(
            patient_id=self.p2.id,
            department_id=self.dept.id,
            assigned_doctor_id=self.doc2.id,
            actor=self.doc2_user,
        )

    def test_unauthenticated_denied(self):
        self.assertEqual(self.client.get("/api/v1/doctor/dashboard/").status_code, status.HTTP_401_UNAUTHORIZED)

    def test_doctor_cannot_enumerate_or_open_unauthorized_patients(self):
        self.client.force_login(self.doc1_user)

        # Queue only contains Doctor 1's patient
        q = self.client.get("/api/v1/doctor/queue/").json()
        self.assertEqual(q["count"], 1)
        self.assertEqual(q["results"][0]["patient_mrn"], "MRN-DP1")

        # Dashboard counts only reflect Doctor 1
        dash = self.client.get("/api/v1/doctor/dashboard/").json()
        self.assertEqual(dash["counts"]["waiting"], 1)

        # Authorized patient summary succeeds and audits
        ok_summary = self.client.get(f"/api/v1/doctor/patients/{self.p1.id}/summary/")
        self.assertEqual(ok_summary.status_code, status.HTTP_200_OK)
        self.assertTrue(
            AuditEvent.objects.filter(action="doctor_portal.patient_viewed", resource_id=str(self.p1.id)).exists()
        )

        # Unauthorized patient summary denied (403)
        denied_summary = self.client.get(f"/api/v1/doctor/patients/{self.p2.id}/summary/")
        self.assertEqual(denied_summary.status_code, status.HTTP_403_FORBIDDEN)

    def test_active_delegation_grants_access_and_expired_does_not(self):
        now = timezone.now()
        delegation = DoctorDelegation.objects.create(
            delegating_doctor=self.doc2,
            delegate_doctor=self.doc1,
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=2),
            reason="On leave",
            is_active=True,
        )

        self.client.force_login(self.doc1_user)
        q = self.client.get("/api/v1/doctor/queue/").json()
        self.assertEqual(q["count"], 2)
        self.assertEqual(
            self.client.get(f"/api/v1/doctor/patients/{self.p2.id}/summary/").status_code,
            status.HTTP_200_OK,
        )

        # Expire delegation -> access revoked
        delegation.ends_at = now - timedelta(minutes=5)
        delegation.save(update_fields=["ends_at"])
        self.assertEqual(
            self.client.get(f"/api/v1/doctor/patients/{self.p2.id}/summary/").status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_follow_up_tasks_filtered_by_doctor(self):
        enc1 = start_encounter_from_visit(visit_id=self.v1.id, actor=self.doc1_user)
        update_draft_encounter(
            encounter=enc1,
            validated_data={
                "chief_complaint": "Headache",
                "follow_up_at": timezone.now() + timedelta(days=7),
                "follow_up_plan": "BP recheck",
            },
            actor=self.doc1_user,
        )
        finalize_encounter(encounter=enc1, actor=self.doc1_user)

        self.client.force_login(self.doc1_user)
        fu1 = self.client.get("/api/v1/doctor/follow-ups/").json()
        self.assertEqual(fu1["count"], 1)

        self.client.force_login(self.doc2_user)
        fu2 = self.client.get("/api/v1/doctor/follow-ups/").json()
        self.assertEqual(fu2["count"], 0)
