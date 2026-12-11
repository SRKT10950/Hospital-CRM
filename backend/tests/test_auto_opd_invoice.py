from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.billing.services import get_patient_balance_summary
from apps.invoices.models import Invoice
from apps.invoices.opd_auto import generate_opd_invoice_for_encounter
from apps.opd.services import finalize_encounter, start_encounter_from_visit
from apps.patients.models import Patient
from apps.reception.models import Visit
from apps.settings_catalog.models import (
    Department,
    DoctorProfile,
    HospitalProfile,
    InvoiceSequence,
    ServiceCatalog,
    TaxCode,
)

User = get_user_model()


class AutomaticOPDInvoiceTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.hospital = HospitalProfile.objects.create(
            code="HOSP-AI",
            legal_name="City Care Hospital",
            display_name="City Care",
            currency="INR",
        )
        self.seq = InvoiceSequence.objects.create(
            hospital=self.hospital,
            financial_year="2026-27",
            prefix="INV-AI-",
            next_number=1,
            is_active=True,
        )
        self.dept = Department.objects.create(hospital=self.hospital, code="GEN", name="General")
        self.doc_user = User.objects.create_user(username="ai_doc", password="Password123!")
        for code, mod in (("opd.view", "opd"), ("opd.manage", "opd"), ("invoices.view", "invoices"), ("invoices.manage", "invoices")):
            p, _ = Permission.objects.get_or_create(code=code, defaults={"name": code, "module": mod})
            role, _ = Role.objects.get_or_create(code="ai_doc_role", defaults={"name": "AI Doc"})
            RolePermission.objects.get_or_create(role=role, permission=p)
        UserRole.objects.create(user=self.doc_user, role=role)

        self.doctor = DoctorProfile.objects.create(
            user=self.doc_user,
            department=self.dept,
            staff_code="DOC-AI",
            full_name="Dr. Priya",
            consultation_fee=Decimal("500.00"),
            revisit_duration=7,
            revisit_unit="days",
        )
        self.tax5 = TaxCode.objects.create(code="GST5", name="GST 5%", rate_percent=Decimal("5.00"))
        self.lab_svc = ServiceCatalog.objects.create(
            code="LAB-1",
            name="CBC",
            category="lab",
            base_fee=Decimal("200.00"),
            tax_code=self.tax5,
        )
        self.patient = Patient.objects.create(
            mrn="MRN-AI1",
            legal_name="Ravi Verma",
            gender="male",
            age=35,
            phone="9876566666",
        )

    def test_auto_invoice_on_opd_finalize_idempotent_and_revisit_waiver(self):
        self.client.force_authenticate(user=self.doc_user)

        # 1. Paid consultation finalized -> auto-generates and posts ONE invoice
        v1 = Visit.objects.create(
            patient=self.patient,
            visit_number="VIS-AI-1",
            token_number=1,
            department=self.dept,
            assigned_doctor=self.doctor,
        )
        e1 = start_encounter_from_visit(visit_id=v1.id, actor=self.doc_user)
        finalize_encounter(encounter=e1, actor=self.doc_user)

        self.assertEqual(Invoice.objects.filter(encounter=e1).count(), 1)
        inv1 = Invoice.objects.get(encounter=e1)
        self.assertEqual(inv1.status, "posted")
        self.assertEqual(inv1.invoice_number, "INV-AI-000001")
        self.assertEqual(inv1.grand_total, Decimal("500.00"))
        self.assertEqual(inv1.doctor_id, self.doctor.id)

        # Invoice creation is NOT payment -> outstanding balance is 500.00
        bal = get_patient_balance_summary(patient_id=self.patient.id)
        self.assertEqual(bal["outstanding_balance"], "500.00")

        # Retrying generate-invoice returns same invoice without duplicate or sequence bump
        retry = self.client.post(f"/api/v1/opd/encounters/{e1.id}/generate-invoice/", {}, format="json")
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.data["id"], str(inv1.id))
        self.assertEqual(Invoice.objects.filter(encounter=e1).count(), 1)

        # Issued invoice is immutable
        self.assertEqual(
            self.client.patch(f"/api/v1/invoices/{inv1.id}/", {"notes": "edit"}, format="json").status_code,
            409,
        )

        # 2. Free revisit with additional lab charge -> consultation waived, lab charge billed
        v2 = Visit.objects.create(
            patient=self.patient,
            visit_number="VIS-AI-2",
            token_number=2,
            department=self.dept,
            assigned_doctor=self.doctor,
        )
        e2 = start_encounter_from_visit(visit_id=v2.id, actor=self.doc_user)
        self.assertTrue(e2.is_free_revisit)
        e2.status = "finalized"
        e2.save(update_fields=["status"])

        inv2 = generate_opd_invoice_for_encounter(
            encounter_id=e2.id,
            additional_lines=[{"service_catalog": self.lab_svc.id, "quantity": "1.00"}],
            actor=self.doc_user,
        )
        self.assertEqual(inv2.status, "posted")
        self.assertEqual(inv2.discount_total, Decimal("500.00"))
        # Lab 200 + 5% tax (10) = 210.00
        self.assertEqual(inv2.grand_total, Decimal("210.00"))
        self.assertTrue(inv2.policy_snapshot["is_free_revisit"])
