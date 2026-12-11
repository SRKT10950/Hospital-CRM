from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.request import Request
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework.views import APIView

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.core.permissions import HasCRMPermission
from apps.opd.services import start_encounter_from_visit
from apps.patient_record.services import upload_patient_document
from apps.patients.models import Patient
from apps.reception.models import Visit
from apps.settings_catalog.models import Department, DoctorProfile, HospitalProfile

User = get_user_model()


class _UnmappedDummyView(APIView):
    permission_classes = [HasCRMPermission]


class RBACHardeningTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.hospital = HospitalProfile.objects.create(
            code="HOSP-RBAC",
            legal_name="City Care Hospital",
            display_name="City Care",
        )
        self.dept = Department.objects.create(hospital=self.hospital, code="GEN", name="General")

        self.no_perm_user = User.objects.create_user(username="rbac_none", password="Password123!")
        self.doc_a_user = User.objects.create_user(username="rbac_doc_a", password="Password123!")
        self.doc_b_user = User.objects.create_user(username="rbac_doc_b", password="Password123!")

        p_opd_v, _ = Permission.objects.get_or_create(code="opd.view", defaults={"name": "opd.view", "module": "opd"})
        p_opd_m, _ = Permission.objects.get_or_create(code="opd.manage", defaults={"name": "opd.manage", "module": "opd"})
        p_doc_v, _ = Permission.objects.get_or_create(
            code="doctor.view", defaults={"name": "doctor.view", "module": "doctor"}
        )

        doc_role = Role.objects.create(code="rbac_doc", name="RBAC Doc")
        for p in (p_opd_v, p_opd_m, p_doc_v):
            RolePermission.objects.create(role=doc_role, permission=p)
        UserRole.objects.create(user=self.doc_a_user, role=doc_role)
        UserRole.objects.create(user=self.doc_b_user, role=doc_role)

        self.doc_a = DoctorProfile.objects.create(
            user=self.doc_a_user,
            department=self.dept,
            staff_code="RBAC-DA",
            full_name="Dr. A",
        )
        self.doc_b = DoctorProfile.objects.create(
            user=self.doc_b_user,
            department=self.dept,
            staff_code="RBAC-DB",
            full_name="Dr. B",
        )

        self.pat_a = Patient.objects.create(mrn="MRN-RA", legal_name="Patient A", gender="male", age=30, phone="9000000001")
        self.pat_b = Patient.objects.create(mrn="MRN-RB", legal_name="Patient B", gender="female", age=32, phone="9000000002")

        self.visit_b = Visit.objects.create(
            patient=self.pat_b,
            visit_number="VIS-RB-1",
            token_number=1,
            department=self.dept,
            assigned_doctor=self.doc_b,
        )
        self.enc_b = start_encounter_from_visit(visit_id=self.visit_b.id, actor=self.doc_b_user)

    def test_has_crm_permission_is_default_deny(self):
        factory = APIRequestFactory()
        django_req = factory.get("/dummy/")
        drf_req = Request(django_req)
        drf_req.user = self.doc_a_user
        perm = HasCRMPermission()
        self.assertFalse(perm.has_permission(drf_req, _UnmappedDummyView()))

    def test_zero_permission_user_denied_on_all_protected_endpoints(self):
        self.client.force_authenticate(user=self.no_perm_user)
        protected_gets = [
            "/api/v1/auth/users/",
            "/api/v1/auth/roles/",
            "/api/v1/settings/hospitals/",
            "/api/v1/settings/vital-definitions/",
            "/api/v1/patients/",
            "/api/v1/reception/queue/",
            "/api/v1/opd/encounters/",
            "/api/v1/doctor/dashboard/",
            "/api/v1/invoices/",
            "/api/v1/billing/payments/",
            "/api/v1/billing/daily-summary/",
            "/api/v1/ipd/admissions/",
            "/api/v1/ipd/beds/availability/",
            "/api/v1/discharges/",
            f"/api/v1/patients/{self.pat_a.id}/timeline/",
        ]
        for url in protected_gets:
            res = self.client.get(url)
            self.assertEqual(res.status_code, 403, f"Expected 403 on {url}, got {res.status_code}")

    def test_cross_doctor_and_cross_patient_idor_blocked(self):
        # Doctor A cannot mutate Doctor B's encounter or access Doctor B's unassigned patient summary
        self.client.force_authenticate(user=self.doc_a_user)
        patch_res = self.client.patch(
            f"/api/v1/opd/encounters/{self.enc_b.id}/",
            {"clinical_notes": "Unauthorized edit"},
            format="json",
        )
        self.assertEqual(patch_res.status_code, 403)

        sum_res = self.client.get(f"/api/v1/doctor/patients/{self.pat_b.id}/summary/")
        self.assertEqual(sum_res.status_code, 403)

        # Cross-patient document download mismatch returns 404 (not leaked)
        doc_b = upload_patient_document(
            patient_id=self.pat_b.id,
            title="Private B",
            uploaded_file=SimpleUploadedFile("b.txt", b"secret-b", content_type="text/plain"),
            actor=self.doc_b_user,
        )
        superuser = User.objects.create_superuser(username="rbac_su", password="Password123!", email="su@test.local")
        self.client.force_authenticate(user=superuser)
        mismatch = self.client.get(f"/api/v1/patients/{self.pat_a.id}/documents/{doc_b.id}/download/")
        self.assertEqual(mismatch.status_code, 404)
