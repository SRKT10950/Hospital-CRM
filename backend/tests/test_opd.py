"""Tests for OPD module: encounter lifecycle, observations, finalization, amendments, and permissions."""
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Permission, Role, RolePermission, User, UserRole
from apps.core.models import AuditEvent
from apps.opd.models import ClinicalNoteVersion
from apps.patients.models import Patient
from apps.reception.services import check_in_visit
from apps.settings_catalog.models import Department, DoctorProfile, HospitalProfile


class OPDEncounterTests(APITestCase):
    def setUp(self):
        self.clinician = User.objects.create_user(username="doc1", password="StrongPassword!123")
        self.other_doc_user = User.objects.create_user(username="doc2", password="StrongPassword!123")
        self.viewer = User.objects.create_user(username="opd_viewer", password="StrongPassword!123")

        perm_view = Permission.objects.create(code="opd.view", name="View OPD", module="opd")
        perm_manage = Permission.objects.create(code="opd.manage", name="Manage OPD", module="opd")

        doc_role = Role.objects.create(code="opd_clinician", name="OPD Clinician")
        RolePermission.objects.create(role=doc_role, permission=perm_view)
        RolePermission.objects.create(role=doc_role, permission=perm_manage)
        UserRole.objects.create(user=self.clinician, role=doc_role)
        UserRole.objects.create(user=self.other_doc_user, role=doc_role)

        view_role = Role.objects.create(code="opd_viewer_role", name="OPD Viewer")
        RolePermission.objects.create(role=view_role, permission=perm_view)
        UserRole.objects.create(user=self.viewer, role=view_role)

        self.hospital = HospitalProfile.objects.create(
            code="MAIN",
            legal_name="Care Hospital",
            display_name="Care Hospital",
        )
        self.dept = Department.objects.create(hospital=self.hospital, code="GEN", name="General Medicine")
        self.doctor1 = DoctorProfile.objects.create(
            user=self.clinician,
            department=self.dept,
            staff_code="DOC-1",
            full_name="Dr. One",
        )
        self.doctor2 = DoctorProfile.objects.create(
            user=self.other_doc_user,
            department=self.dept,
            staff_code="DOC-2",
            full_name="Dr. Two",
        )
        self.patient = Patient.objects.create(mrn="MRN-OPD1", legal_name="Sita Devi", age=38)
        self.visit = check_in_visit(
            patient_id=self.patient.id,
            department_id=self.dept.id,
            assigned_doctor_id=self.doctor1.id,
            actor=self.clinician,
        )

    def test_permissions_and_object_boundary(self):
        self.assertEqual(self.client.get("/api/v1/opd/queue/").status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get("/api/v1/opd/queue/").status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.client.post("/api/v1/opd/encounters/", data={"visit": str(self.visit.id)}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Doctor 1 starts encounter
        self.client.force_login(self.clinician)
        enc = self.client.post(
            "/api/v1/opd/encounters/",
            data={"visit": str(self.visit.id), "chief_complaint": "Fever"},
            format="json",
        ).json()

        # Doctor 2 cannot modify Doctor 1's assigned encounter
        self.client.force_login(self.other_doc_user)
        denied_patch = self.client.patch(
            f"/api/v1/opd/encounters/{enc['id']}/",
            data={"clinical_notes": "Unauthorized edit"},
            format="json",
        )
        self.assertEqual(denied_patch.status_code, status.HTTP_403_FORBIDDEN)

    def test_encounter_lifecycle_observations_finalize_and_amendment(self):
        self.client.force_login(self.clinician)

        # Start encounter
        start_resp = self.client.post(
            "/api/v1/opd/encounters/",
            data={"visit": str(self.visit.id), "chief_complaint": "Persistent cough"},
            format="json",
        )
        self.assertEqual(start_resp.status_code, status.HTTP_201_CREATED)
        enc_id = start_resp.json()["id"]
        self.visit.refresh_from_db()
        self.assertEqual(self.visit.status, "in_consultation")

        # Duplicate encounter for same visit -> 409
        self.assertEqual(
            self.client.post("/api/v1/opd/encounters/", data={"visit": str(self.visit.id)}, format="json").status_code,
            status.HTTP_409_CONFLICT,
        )

        # Out-of-range observation -> 400
        bad_obs = self.client.post(
            f"/api/v1/opd/encounters/{enc_id}/observations/",
            data={"code": "spo2", "value": "150", "unit": "%"},
            format="json",
        )
        self.assertEqual(bad_obs.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid observation -> 201
        ok_obs = self.client.post(
            f"/api/v1/opd/encounters/{enc_id}/observations/",
            data={"code": "spo2", "value": "98", "unit": "%"},
            format="json",
        )
        self.assertEqual(ok_obs.status_code, status.HTTP_201_CREATED)

        # Update draft notes & diagnosis
        patch_resp = self.client.patch(
            f"/api/v1/opd/encounters/{enc_id}/",
            data={
                "clinical_notes": "Clear chest, mild viral URI.",
                "diagnosis_summary": "Acute upper respiratory infection",
                "follow_up_plan": "Review in 5 days if fever persists.",
            },
            format="json",
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)

        # Finalize
        fin_resp = self.client.post(f"/api/v1/opd/encounters/{enc_id}/finalize/")
        self.assertEqual(fin_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(fin_resp.json()["status"], "finalized")
        self.assertEqual(len(fin_resp.json()["note_versions"]), 1)
        self.visit.refresh_from_db()
        self.assertEqual(self.visit.status, "completed")

        # Direct edit after finalize blocked -> 409
        blocked_edit = self.client.patch(
            f"/api/v1/opd/encounters/{enc_id}/",
            data={"clinical_notes": "Silent overwrite"},
            format="json",
        )
        self.assertEqual(blocked_edit.status_code, status.HTTP_409_CONFLICT)

        # Amendment creates v2 and preserves v1
        amend_resp = self.client.post(
            f"/api/v1/opd/encounters/{enc_id}/amend/",
            data={
                "content": "Clear chest, mild viral URI. Added hydration advice.",
                "diagnosis_summary": "Acute upper respiratory infection",
                "amendment_reason": "Added discharge hydration instructions",
            },
            format="json",
        )
        self.assertEqual(amend_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(amend_resp.json()["version_number"], 2)
        self.assertTrue(amend_resp.json()["is_amendment"])
        self.assertEqual(ClinicalNoteVersion.objects.filter(encounter_id=enc_id).count(), 2)
        self.assertTrue(AuditEvent.objects.filter(action="opd.encounter_amended", resource_id=enc_id).exists())

    def test_finalize_without_notes_or_complaint_succeeds(self):
        self.client.force_login(self.clinician)
        enc = self.client.post(
            "/api/v1/opd/encounters/",
            data={"visit": str(self.visit.id)},
            format="json",
        ).json()
        fin_resp = self.client.post(f"/api/v1/opd/encounters/{enc['id']}/finalize/")
        self.assertEqual(fin_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(fin_resp.json()["status"], "finalized")
