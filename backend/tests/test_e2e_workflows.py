from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.core.models import AuditEvent
from apps.patients.models import Patient
from apps.settings_catalog.models import (
    Bed,
    Department,
    DoctorProfile,
    HospitalProfile,
    InvoiceSequence,
    PaymentMethod,
    ServiceCatalog,
    TaxCode,
    Ward,
)

User = get_user_model()


class EndToEndIntegrationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.hospital = HospitalProfile.objects.create(
            code="HOSP-E2E",
            legal_name="City Care Hospital Pvt Ltd",
            display_name="City Care Hospital",
            currency="INR",
        )
        self.sequence = InvoiceSequence.objects.create(
            hospital=self.hospital,
            financial_year="2026-27",
            prefix="INV-2026-",
            next_number=1,
            is_active=True,
        )
        self.dept = Department.objects.create(hospital=self.hospital, code="GEN", name="General Medicine")
        self.doctor_user = User.objects.create_user(username="e2e_doctor", password="Password123!")
        self.doctor = DoctorProfile.objects.create(
            user=self.doctor_user,
            department=self.dept,
            staff_code="DOC-E2E",
            full_name="Dr. Arjun Mehta",
            consultation_fee=Decimal("500.00"),
        )
        self.tax_gst = TaxCode.objects.create(code="GST5", name="GST 5%", rate_percent=Decimal("5.00"))
        self.svc_consult = ServiceCatalog.objects.create(
            code="CONS-E2E",
            name="OPD Consultation",
            category="consultation",
            base_fee=Decimal("500.00"),
            tax_code=self.tax_gst,
        )
        self.svc_bed = ServiceCatalog.objects.create(
            code="BED-E2E",
            name="Ward Bed Charge",
            category="bed_charge",
            base_fee=Decimal("1000.00"),
        )
        self.method_cash = PaymentMethod.objects.create(code="CASH", name="Cash", requires_reference=False)
        self.ward = Ward.objects.create(hospital=self.hospital, name="Ward 1", ward_type="general")
        self.bed1 = Bed.objects.create(ward=self.ward, bed_number="B-101", status="available")
        self.bed2 = Bed.objects.create(ward=self.ward, bed_number="B-102", status="available")

        self.admin_staff = User.objects.create_user(username="e2e_staff", password="Password123!")
        self.restricted_user = User.objects.create_user(username="e2e_restricted", password="Password123!")

        perm_codes = [
            ("patients.view", "patients"),
            ("patients.create", "patients"),
            ("reception.view", "reception"),
            ("reception.manage", "reception"),
            ("opd.view", "opd"),
            ("opd.manage", "opd"),
            ("opd.manage_all", "opd"),
            ("invoices.view", "invoices"),
            ("invoices.manage", "invoices"),
            ("invoices.post", "invoices"),
            ("billing.view", "billing"),
            ("billing.collect", "billing"),
            ("ipd.view", "ipd"),
            ("ipd.manage", "ipd"),
            ("discharge.view", "discharge"),
            ("discharge.manage", "discharge"),
            ("discharge.authorize", "discharge"),
            ("patient_record.view", "patient_record"),
        ]
        full_role = Role.objects.create(code="e2e_full", name="E2E Full")
        for code, mod in perm_codes:
            perm, _ = Permission.objects.get_or_create(code=code, defaults={"name": code, "module": mod})
            RolePermission.objects.create(role=full_role, permission=perm)
        UserRole.objects.create(user=self.admin_staff, role=full_role)

    def test_e2e_reception_opd_invoice_payment_and_timeline(self):
        self.client.force_authenticate(user=self.admin_staff)

        # 1. Register patient
        pat_res = self.client.post(
            "/api/v1/patients/",
            {
                "legal_name": "Neha Kulkarni",
                "gender": "female",
                "age": 31,
                "phone": "9876511111",
            },
            format="json",
        )
        self.assertEqual(pat_res.status_code, 201, pat_res.data)
        patient_id = pat_res.data["id"]

        # 2. Reception check-in
        visit_res = self.client.post(
            "/api/v1/reception/visits/check-in/",
            {
                "patient": patient_id,
                "department": str(self.dept.id),
                "assigned_doctor": str(self.doctor.id),
                "visit_type": "opd",
            },
            format="json",
        )
        self.assertEqual(visit_res.status_code, 201, visit_res.data)
        visit_id = visit_res.data["id"]

        # 3. OPD encounter -> observation -> finalize
        enc_res = self.client.post(
            "/api/v1/opd/encounters/",
            {"visit": visit_id, "chief_complaint": "Headache"},
            format="json",
        )
        self.assertEqual(enc_res.status_code, 201, enc_res.data)
        enc_id = enc_res.data["id"]

        obs_res = self.client.post(
            f"/api/v1/opd/encounters/{enc_id}/observations/",
            {"code": "temperature_c", "value": "37.2", "unit": "C"},
            format="json",
        )
        self.assertEqual(obs_res.status_code, 201)

        fin_res = self.client.post(f"/api/v1/opd/encounters/{enc_id}/finalize/", {}, format="json")
        self.assertEqual(fin_res.status_code, 200)
        self.assertEqual(fin_res.data["status"], "finalized")

        # 4. Auto-generated OPD invoice (500.00) + additional manual OPD invoice (525.00)
        auto_inv = self.client.get(f"/api/v1/invoices/?patient_id={patient_id}").data["results"][0]
        self.assertEqual(auto_inv["status"], "posted")
        self.assertEqual(auto_inv["grand_total"], "500.00")

        inv_res = self.client.post(
            "/api/v1/invoices/",
            {
                "patient": patient_id,
                "visit": visit_id,
                "lines": [{"service_catalog": str(self.svc_consult.id), "quantity": "1.00"}],
            },
            format="json",
        )
        self.assertEqual(inv_res.status_code, 201)
        inv_id = inv_res.data["id"]

        post_res = self.client.post(
            f"/api/v1/invoices/{inv_id}/post/",
            {"idempotency_key": "e2e-opd-post-1"},
            format="json",
        )
        self.assertEqual(post_res.status_code, 200)
        self.assertEqual(post_res.data["grand_total"], "525.00")

        # 5. Collect split payment -> Receipt -> 0.00 balance
        pay_res = self.client.post(
            "/api/v1/billing/payments/",
            {
                "patient": patient_id,
                "payment_method": str(self.method_cash.id),
                "amount": "1025.00",
                "idempotency_key": "e2e-opd-pay-1",
                "allocations": [
                    {"invoice": auto_inv["id"], "amount": "500.00"},
                    {"invoice": inv_id, "amount": "525.00"},
                ],
            },
            format="json",
        )
        self.assertEqual(pay_res.status_code, 201)
        self.assertTrue(pay_res.data["receipt_number"].startswith("RCP-"))

        bal_res = self.client.get(f"/api/v1/billing/patients/{patient_id}/balance/")
        self.assertEqual(bal_res.status_code, 200)
        self.assertEqual(bal_res.data["outstanding_balance"], "0.00")

        # 6. Unified timeline includes OPD, invoice, and payment; unauthorized user denied
        tl_res = self.client.get(f"/api/v1/patients/{patient_id}/timeline/")
        self.assertEqual(tl_res.status_code, 200)
        event_types = {item["event_type"] for item in tl_res.data["results"]}
        self.assertTrue({"opd_encounter", "invoice", "payment"}.issubset(event_types))

        self.client.force_authenticate(user=self.restricted_user)
        self.assertEqual(self.client.get(f"/api/v1/patients/{patient_id}/timeline/").status_code, 403)

    def test_e2e_ipd_transfer_charges_invoice_payment_and_discharge(self):
        self.client.force_authenticate(user=self.admin_staff)
        patient = Patient.objects.create(
            mrn="MRN-E2E-2",
            legal_name="Sanjay Deshmukh",
            gender="male",
            age=58,
            phone="9876522222",
        )

        # 1. Admit onto bed1
        adm_res = self.client.post(
            "/api/v1/ipd/admissions/",
            {
                "patient": str(patient.id),
                "admitting_doctor": str(self.doctor.id),
                "bed": str(self.bed1.id),
                "reason_for_admission": "Post-op care",
            },
            format="json",
        )
        self.assertEqual(adm_res.status_code, 201)
        adm_id = adm_res.data["id"]

        # 2. Transfer bed1 -> bed2
        tr_res = self.client.post(
            f"/api/v1/ipd/admissions/{adm_id}/transfer/",
            {"to_bed": str(self.bed2.id), "reason": "Patient preference"},
            format="json",
        )
        self.assertEqual(tr_res.status_code, 200)
        self.bed1.refresh_from_db()
        self.bed2.refresh_from_db()
        self.assertEqual(self.bed1.status, "available")
        self.assertEqual(self.bed2.status, "occupied")

        # 3. Capture daily charge & mark discharge-ready
        chg_res = self.client.post(
            f"/api/v1/ipd/admissions/{adm_id}/charges/",
            {"service_catalog": str(self.svc_bed.id), "quantity": "2.00"},
            format="json",
        )
        self.assertEqual(chg_res.status_code, 201)
        self.assertEqual(self.client.post(f"/api/v1/ipd/admissions/{adm_id}/discharge-ready/", {}, format="json").status_code, 200)

        # 4. Plan discharge -> generate final invoice -> post -> pay
        dis_res = self.client.post(
            "/api/v1/discharges/",
            {
                "admission": adm_id,
                "summary": "Recovered well.",
                "instructions": "Continue oral meds.",
                "require_financial_clearance": True,
            },
            format="json",
        )
        self.assertEqual(dis_res.status_code, 201)
        dis_id = dis_res.data["id"]

        fin_inv = self.client.post(f"/api/v1/discharges/{dis_id}/generate-final-invoice/", {}, format="json")
        self.assertEqual(fin_inv.status_code, 201)
        inv_id = fin_inv.data["id"]

        self.assertEqual(self.client.post(f"/api/v1/invoices/{inv_id}/post/", {}, format="json").status_code, 200)
        self.assertEqual(
            self.client.post(
                "/api/v1/billing/payments/",
                {
                    "patient": str(patient.id),
                    "payment_method": str(self.method_cash.id),
                    "amount": "2000.00",
                    "idempotency_key": "e2e-ipd-pay-1",
                    "allocations": [{"invoice": inv_id, "amount": "2000.00"}],
                },
                format="json",
            ).status_code,
            201,
        )

        # 5. Clearances -> Complete discharge -> bed2 released
        self.assertEqual(
            self.client.patch(
                f"/api/v1/discharges/{dis_id}/",
                {"clinical_cleared": True, "financial_cleared": True},
                format="json",
            ).status_code,
            200,
        )
        comp_res = self.client.post(f"/api/v1/discharges/{dis_id}/complete/", {}, format="json")
        self.assertEqual(comp_res.status_code, 200)
        self.assertEqual(comp_res.data["status"], "completed")

        self.bed2.refresh_from_db()
        self.assertEqual(self.bed2.status, "available")
        self.assertEqual(self.client.post(f"/api/v1/discharges/{dis_id}/complete/", {}, format="json").status_code, 409)

        # 6. Audit trail & unified timeline
        tl_res = self.client.get(f"/api/v1/patients/{patient.id}/timeline/")
        self.assertEqual(tl_res.status_code, 200)
        event_types = {item["event_type"] for item in tl_res.data["results"]}
        self.assertTrue({"ipd_admission", "discharge", "invoice", "payment"}.issubset(event_types))
        self.assertTrue(AuditEvent.objects.filter(action="discharge.completed").exists())
