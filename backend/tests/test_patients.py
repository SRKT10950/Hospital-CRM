"""Tests for Patient Master module."""
from datetime import timedelta

from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Permission, Role, RolePermission, User, UserRole
from apps.core.models import AuditEvent
from apps.patients.models import Patient, PatientMergeEvent
from apps.patients.services import record_patient_visit


class PatientMasterTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="registrar", password="StrongPassword!123")
        self.readonly_user = User.objects.create_user(username="viewer", password="StrongPassword!123")

        self.perm_view = Permission.objects.create(code="patients.view", name="View Patients", module="patients")
        self.perm_create = Permission.objects.create(code="patients.create", name="Create Patients", module="patients")
        self.perm_update = Permission.objects.create(code="patients.update", name="Update Patients", module="patients")
        self.perm_merge = Permission.objects.create(code="patients.merge", name="Merge Patients", module="patients")

        self.registrar_role = Role.objects.create(code="patient_registrar", name="Patient Registrar")
        for perm in (self.perm_view, self.perm_create, self.perm_update, self.perm_merge):
            RolePermission.objects.create(role=self.registrar_role, permission=perm)
        UserRole.objects.create(user=self.user, role=self.registrar_role)

        self.viewer_role = Role.objects.create(code="patient_viewer", name="Patient Viewer")
        RolePermission.objects.create(role=self.viewer_role, permission=self.perm_view)
        UserRole.objects.create(user=self.readonly_user, role=self.viewer_role)

    def test_unauthenticated_denied(self):
        resp = self.client.get("/api/v1/patients/")
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_permission_boundaries(self):
        self.client.force_login(self.readonly_user)
        self.assertEqual(self.client.get("/api/v1/patients/").status_code, status.HTTP_200_OK)
        create_resp = self.client.post("/api/v1/patients/", data={"legal_name": "Test Person"}, format="json")
        self.assertEqual(create_resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_create_validation_and_uniqueness(self):
        self.client.force_login(self.user)

        # Future DOB rejected
        future_dob = (timezone.localdate() + timedelta(days=2)).isoformat()
        bad_dob = self.client.post(
            "/api/v1/patients/",
            data={"legal_name": "Future Patient", "date_of_birth": future_dob},
            format="json",
        )
        self.assertEqual(bad_dob.status_code, status.HTTP_400_BAD_REQUEST)

        # Bad phone rejected
        bad_phone = self.client.post(
            "/api/v1/patients/",
            data={"legal_name": "Bad Phone", "phone": "abc", "age": 30},
            format="json",
        )
        self.assertEqual(bad_phone.status_code, status.HTTP_400_BAD_REQUEST)

        # Missing both DOB and age rejected
        missing_age = self.client.post(
            "/api/v1/patients/",
            data={"legal_name": "No Age Or DOB"},
            format="json",
        )
        self.assertEqual(missing_age.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid create with explicit MRN, DOB (auto-calculates age), gender, identifier, and contact
        resp = self.client.post(
            "/api/v1/patients/",
            data={
                "mrn": "MRN-1001",
                "legal_name": "Asha Rao",
                "preferred_name": "Asha",
                "date_of_birth": "1990-05-12",
                "gender": "female",
                "phone": "+91 9876543210",
                "email": "asha@example.org",
                "city": "Bengaluru",
                "identifiers": [
                    {"identifier_type": "national_id", "identifier_value": "NID-9988", "issuer": "GOV"},
                ],
                "contacts": [
                    {
                        "contact_type": "emergency",
                        "name": "Ravi Rao",
                        "relationship": "Spouse",
                        "phone": "+91 9876500000",
                        "is_emergency": True,
                    },
                ],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        data = resp.json()
        self.assertEqual(data["mrn"], "MRN-1001")
        self.assertEqual(data["gender"], "female")
        self.assertIsNotNone(data["age"])
        self.assertEqual(len(data["identifiers"]), 1)
        self.assertEqual(len(data["contacts"]), 1)
        self.assertTrue(AuditEvent.objects.filter(action="patient.created", resource_id=data["id"]).exists())

        # Duplicate MRN in same hospital -> 409 Conflict
        dup = self.client.post(
            "/api/v1/patients/",
            data={"mrn": "MRN-1001", "legal_name": "Duplicate MRN", "age": 40},
            format="json",
        )
        self.assertEqual(dup.status_code, status.HTTP_409_CONFLICT)

    def test_search_pagination_update_and_deactivate(self):
        self.client.force_login(self.user)
        p1 = Patient.objects.create(mrn="MRN-2001", legal_name="Kiran Kumar", phone="9990001111")
        Patient.objects.create(mrn="MRN-2002", legal_name="Meera Nair", phone="9990002222")

        list_resp = self.client.get("/api/v1/patients/?search=Kiran&page=1&page_size=1")
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        body = list_resp.json()
        self.assertEqual(body["count"], 1)
        self.assertEqual(body["results"][0]["mrn"], "MRN-2001")

        # Detail audit
        detail_resp = self.client.get(f"/api/v1/patients/{p1.id}/")
        self.assertEqual(detail_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(AuditEvent.objects.filter(action="patient.viewed", resource_id=str(p1.id)).exists())

        # Update
        patch_resp = self.client.patch(
            f"/api/v1/patients/{p1.id}/",
            data={"city": "Chennai", "age": 35, "gender": "male"},
            format="json",
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.json()["city"], "Chennai")
        self.assertEqual(patch_resp.json()["age"], 35)
        self.assertEqual(patch_resp.json()["gender"], "male")
        self.assertTrue(AuditEvent.objects.filter(action="patient.updated", resource_id=str(p1.id)).exists())

        # MRN is non-editable once assigned
        mrn_change = self.client.patch(
            f"/api/v1/patients/{p1.id}/",
            data={"mrn": "MRN-CHANGED"},
            format="json",
        )
        self.assertEqual(mrn_change.status_code, status.HTTP_400_BAD_REQUEST)

        # Deactivate
        deact_resp = self.client.post(f"/api/v1/patients/{p1.id}/deactivate/")
        self.assertEqual(deact_resp.status_code, status.HTTP_200_OK)
        self.assertFalse(deact_resp.json()["is_active"])
        self.assertTrue(AuditEvent.objects.filter(action="patient.deactivated", resource_id=str(p1.id)).exists())

        # Deactivate again -> 409
        deact_again = self.client.post(f"/api/v1/patients/{p1.id}/deactivate/")
        self.assertEqual(deact_again.status_code, status.HTTP_409_CONFLICT)

    def test_duplicate_review_and_merge_workflow(self):
        self.client.force_login(self.user)
        p_source = self.client.post(
            "/api/v1/patients/",
            data={
                "mrn": "MRN-3001",
                "legal_name": "Suresh Verma",
                "phone": "9811122233",
                "date_of_birth": "1985-01-15",
                "identifiers": [{"identifier_type": "passport", "identifier_value": "P12345", "issuer": "IN"}],
            },
            format="json",
        ).json()
        p_target = self.client.post(
            "/api/v1/patients/",
            data={
                "mrn": "MRN-3002",
                "legal_name": "Suresh Verma",
                "phone": "9811122233",
                "date_of_birth": "1985-01-15",
            },
            format="json",
        ).json()

        dup_resp = self.client.get(f"/api/v1/patients/{p_target['id']}/duplicates/")
        self.assertEqual(dup_resp.status_code, status.HTTP_200_OK)
        candidates = dup_resp.json()["results"]
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["patient"]["id"], p_source["id"])
        self.assertIn("phone", candidates[0]["match_reasons"])

        # Viewer without merge permission is denied
        self.client.force_login(self.readonly_user)
        denied_merge = self.client.post(
            "/api/v1/patients/merge/",
            data={
                "source_patient_id": p_source["id"],
                "target_patient_id": p_target["id"],
                "reason": "Duplicate registration",
            },
            format="json",
        )
        self.assertEqual(denied_merge.status_code, status.HTTP_403_FORBIDDEN)

        # Registrar merges
        self.client.force_login(self.user)
        merge_resp = self.client.post(
            "/api/v1/patients/merge/",
            data={
                "source_patient_id": p_source["id"],
                "target_patient_id": p_target["id"],
                "reason": "Confirmed duplicate registration by staff",
            },
            format="json",
        )
        self.assertEqual(merge_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(PatientMergeEvent.objects.filter(source_patient_id=p_source["id"]).exists())
        self.assertTrue(AuditEvent.objects.filter(action="patient.merged", resource_id=p_target["id"]).exists())

        # Target now has the moved identifier; source is inactive and merged
        target_detail = self.client.get(f"/api/v1/patients/{p_target['id']}/").json()
        self.assertEqual(len(target_detail["identifiers"]), 1)

        source_detail = self.client.get(f"/api/v1/patients/{p_source['id']}/").json()
        self.assertFalse(source_detail["is_active"])
        self.assertEqual(source_detail["merged_into"], p_target["id"])

        # Updating merged source or re-merging returns 409
        self.assertEqual(
            self.client.patch(f"/api/v1/patients/{p_source['id']}/", data={"city": "Delhi"}, format="json").status_code,
            status.HTTP_409_CONFLICT,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/patients/merge/",
                data={
                    "source_patient_id": p_source["id"],
                    "target_patient_id": p_target["id"],
                    "reason": "Retry",
                },
                format="json",
            ).status_code,
            status.HTTP_409_CONFLICT,
        )

    def test_portal_password_hashing_and_update(self):
        self.client.force_login(self.user)

        # Short password rejected
        bad = self.client.post(
            "/api/v1/patients/",
            data={"legal_name": "Portal User", "age": 28, "password": "short"},
            format="json",
        )
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid password hashed and never exposed
        created = self.client.post(
            "/api/v1/patients/",
            data={"legal_name": "Portal User", "age": 28, "password": "PatientPass!123"},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        data = created.json()
        self.assertTrue(data["has_portal_password"])
        self.assertNotIn("password", data)
        self.assertNotIn("password_hash", data)

        patient = Patient.objects.get(id=data["id"])
        self.assertNotEqual(patient.password_hash, "PatientPass!123")
        self.assertTrue(patient.check_portal_password("PatientPass!123"))

        # Blank password on PATCH preserves existing password
        self.client.patch(
            f"/api/v1/patients/{patient.id}/",
            data={"city": "Pune", "password": ""},
            format="json",
        )
        patient.refresh_from_db()
        self.assertTrue(patient.check_portal_password("PatientPass!123"))

    def test_last_visit_date_and_inactivity_policy(self):
        self.client.force_login(self.user)
        today = timezone.localdate()
        stale_patient = Patient.objects.create(
            mrn="MRN-STALE",
            legal_name="Stale Patient",
            last_visit_date=today - timedelta(days=800),
        )
        recent_patient = Patient.objects.create(
            mrn="MRN-RECENT",
            legal_name="Recent Patient",
        )
        record_patient_visit(patient=recent_patient, visit_date=today - timedelta(days=10), actor=self.user)
        recent_patient.refresh_from_db()
        self.assertEqual(recent_patient.last_visit_date, today - timedelta(days=10))

        # Detail reports stale flag
        detail = self.client.get(f"/api/v1/patients/{stale_patient.id}/").json()
        self.assertTrue(detail["is_stale_for_inactivity"])
        self.assertEqual(detail["inactivity_threshold_years"], 2)

        # Deactivate stale endpoint marks >2yr patient inactive and leaves recent active
        sweep = self.client.post("/api/v1/patients/deactivate-stale/")
        self.assertEqual(sweep.status_code, status.HTTP_200_OK)
        self.assertEqual(sweep.json()["deactivated_count"], 1)
        stale_patient.refresh_from_db()
        recent_patient.refresh_from_db()
        self.assertFalse(stale_patient.is_active)
        self.assertTrue(recent_patient.is_active)

        # Configurable threshold via setting
        with override_settings(PATIENT_INACTIVITY_YEARS=1):
            p_18m = Patient.objects.create(
                mrn="MRN-18M",
                legal_name="Eighteen Months",
                last_visit_date=today - timedelta(days=400),
            )
            detail_18m = self.client.get(f"/api/v1/patients/{p_18m.id}/").json()
            self.assertTrue(detail_18m["is_stale_for_inactivity"])
            self.assertEqual(detail_18m["inactivity_threshold_years"], 1)
