import shutil
import tempfile
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.core.models import AuditEvent
from apps.invoices.services import create_draft_invoice, post_invoice
from apps.opd.models import OPDEncounter
from apps.patients.models import Patient
from apps.reception.models import Visit
from apps.settings_catalog.models import (
    Department,
    HospitalProfile,
    InvoiceSequence,
    ServiceCatalog,
)

User = get_user_model()
TEMP_STORAGE = tempfile.mkdtemp(prefix="hcrm_test_priv_")


@override_settings(PRIVATE_STORAGE_ROOT=TEMP_STORAGE)
class PatientRecordTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_STORAGE, ignore_errors=True)

    def setUp(self):
        self.client = APIClient()
        self.hospital = HospitalProfile.objects.create(
            code="HOSP-1",
            legal_name="City Care Hospital Pvt Ltd",
            display_name="City Care Hospital",
            currency="INR",
        )
        self.dept = Department.objects.create(hospital=self.hospital, code="GEN", name="General")
        self.sequence = InvoiceSequence.objects.create(
            hospital=self.hospital,
            financial_year="2026-27",
            prefix="INV-2026-",
            next_number=1,
            is_active=True,
        )
        self.service = ServiceCatalog.objects.create(
            code="CONS",
            name="Consultation",
            category="consultation",
            base_fee=Decimal("500.00"),
        )
        self.patient = Patient.objects.create(
            mrn="MRN-5001",
            legal_name="Vikram Patel",
            gender="male",
            age=45,
            phone="9876500031",
        )
        self.visit = Visit.objects.create(
            patient=self.patient,
            visit_number="VIS-5001",
            token_number=1,
            department=self.dept,
        )
        self.encounter = OPDEncounter.objects.create(
            visit=self.visit,
            patient=self.patient,
            chief_complaint="Fever",
            diagnosis_summary="Viral fever",
        )

        self.biller = User.objects.create_user(username="pr_biller", password="Password123!")
        self.doctor = User.objects.create_user(username="pr_doctor", password="Password123!")

        p_pr_view = Permission.objects.create(code="patient_record.view", name="View Chart", module="patient_record")
        p_doc_mgr = Permission.objects.create(
            code="patient_record.manage_documents", name="Upload Docs", module="patient_record"
        )
        p_inv = Permission.objects.create(code="invoices.view", name="View Invoices", module="invoices")
        p_opd = Permission.objects.create(code="opd.view", name="View OPD", module="opd")

        biller_role = Role.objects.create(code="pr_biller", name="PR Biller")
        RolePermission.objects.create(role=biller_role, permission=p_pr_view)
        RolePermission.objects.create(role=biller_role, permission=p_inv)
        UserRole.objects.create(user=self.biller, role=biller_role)

        doc_role = Role.objects.create(code="pr_doctor", name="PR Doctor")
        RolePermission.objects.create(role=doc_role, permission=p_pr_view)
        RolePermission.objects.create(role=doc_role, permission=p_opd)
        RolePermission.objects.create(role=doc_role, permission=p_doc_mgr)
        UserRole.objects.create(user=self.doctor, role=doc_role)

        d1 = create_draft_invoice(
            patient_id=self.patient.id,
            visit_id=self.visit.id,
            lines=[{"service_catalog": self.service.id, "quantity": "1.00"}],
            actor=self.doctor,
        )
        post_invoice(invoice_id=d1.id, actor=self.doctor)

    def test_section_permissions_pagination_and_audit(self):
        # Biller cannot request OPD section -> 403
        self.client.force_authenticate(user=self.biller)
        denied = self.client.get(f"/api/v1/patients/{self.patient.id}/timeline/?sections=opd")
        self.assertEqual(denied.status_code, 403)

        # Default timeline for biller only includes permitted sections (billing, documents)
        biller_tl = self.client.get(f"/api/v1/patients/{self.patient.id}/timeline/?purpose=billing_audit")
        self.assertEqual(biller_tl.status_code, 200, biller_tl.data)
        self.assertNotIn("opd", biller_tl.data["permitted_sections"])
        self.assertIn("billing", biller_tl.data["permitted_sections"])
        self.assertTrue(all(item["section"] != "opd" for item in biller_tl.data["results"]))

        # Doctor sees OPD and can paginate with page_size=1
        self.client.force_authenticate(user=self.doctor)
        doc_tl = self.client.get(f"/api/v1/patients/{self.patient.id}/timeline/?sections=opd,documents&page=1&page_size=1")
        self.assertEqual(doc_tl.status_code, 200)
        self.assertEqual(len(doc_tl.data["results"]), 1)
        self.assertEqual(doc_tl.data["results"][0]["section"], "opd")
        self.assertTrue(AuditEvent.objects.filter(action="patient_record.timeline_viewed").exists())

    def test_private_document_upload_restricted_access_and_download(self):
        self.client.force_authenticate(user=self.doctor)
        file_obj = SimpleUploadedFile("lab.pdf", b"%PDF-1.4 sample lab report", content_type="application/pdf")
        up_res = self.client.post(
            f"/api/v1/patients/{self.patient.id}/documents/",
            {"title": "CBC Lab Report", "document_type": "lab_report", "sensitivity": "restricted", "file": file_obj},
            format="multipart",
        )
        self.assertEqual(up_res.status_code, 201, up_res.data)
        self.assertNotIn("storage_key", up_res.data)
        doc_id = up_res.data["id"]

        # Biller without restricted/opd permission cannot download restricted document -> 403
        self.client.force_authenticate(user=self.biller)
        dl_denied = self.client.get(f"/api/v1/patients/{self.patient.id}/documents/{doc_id}/download/")
        self.assertEqual(dl_denied.status_code, 403)

        # Doctor can download and AuditEvent is recorded
        self.client.force_authenticate(user=self.doctor)
        dl_ok = self.client.get(f"/api/v1/patients/{self.patient.id}/documents/{doc_id}/download/")
        self.assertEqual(dl_ok.status_code, 200)
        content = b"".join(dl_ok.streaming_content)
        self.assertEqual(content, b"%PDF-1.4 sample lab report")
        self.assertTrue(AuditEvent.objects.filter(action="patient_record.document_downloaded").exists())
