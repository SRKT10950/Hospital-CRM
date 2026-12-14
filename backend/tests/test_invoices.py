import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.core.models import AuditEvent
from apps.invoices.models import Invoice, InvoiceAdjustment
from apps.patients.models import Patient
from apps.reception.models import Visit
from apps.settings_catalog.models import (
    Department,
    HospitalProfile,
    InvoiceSequence,
    ServiceCatalog,
    TaxCode,
)

User = get_user_model()


class InvoiceWorkflowTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.hospital = HospitalProfile.objects.create(
            code="HOSP-1",
            legal_name="City Care Hospital Pvt Ltd",
            display_name="City Care Hospital",
            currency="INR",
        )
        self.department = Department.objects.create(
            hospital=self.hospital,
            code="GEN",
            name="General Medicine",
        )
        self.tax_gst18 = TaxCode.objects.create(
            code="GST18",
            name="GST 18%",
            rate_percent=Decimal("18.00"),
        )
        self.service_consult = ServiceCatalog.objects.create(
            code="CONS-GEN",
            name="General Consultation",
            category="consultation",
            base_fee=Decimal("500.00"),
            tax_code=self.tax_gst18,
        )
        self.service_lab = ServiceCatalog.objects.create(
            code="LAB-CBC",
            name="Complete Blood Count",
            category="lab",
            base_fee=Decimal("300.00"),
            tax_code=None,
        )
        self.sequence = InvoiceSequence.objects.create(
            hospital=self.hospital,
            financial_year="2026-27",
            prefix="INV-2026-",
            next_number=1,
            is_active=True,
        )

        self.patient = Patient.objects.create(
            mrn="MRN-1001",
            legal_name="Aarav Sharma",
            gender="male",
            age=34,
            phone="9876543210",
        )
        self.other_patient = Patient.objects.create(
            mrn="MRN-1002",
            legal_name="Priya Nair",
            gender="female",
            age=29,
            phone="9876543211",
        )
        self.visit = Visit.objects.create(
            patient=self.patient,
            visit_number="VIS-2026-001",
            token_number=1,
            department=self.department,
        )

        self.billing_user = User.objects.create_user(username="biller", password="Password123!")
        self.viewer_user = User.objects.create_user(username="viewer", password="Password123!")

        perm_view = Permission.objects.create(code="invoices.view", name="View Invoices", module="invoices")
        perm_manage = Permission.objects.create(code="invoices.manage", name="Manage Invoices", module="invoices")
        perm_post = Permission.objects.create(code="invoices.post", name="Post Invoices", module="invoices")
        perm_void = Permission.objects.create(code="invoices.void", name="Void Invoices", module="invoices")
        perm_adjust = Permission.objects.create(code="invoices.adjust", name="Adjust Invoices", module="invoices")

        biller_role = Role.objects.create(code="billing_clerk", name="Billing Clerk")
        for perm in (perm_view, perm_manage, perm_post, perm_void, perm_adjust):
            RolePermission.objects.create(role=biller_role, permission=perm)
        UserRole.objects.create(user=self.billing_user, role=biller_role)

        viewer_role = Role.objects.create(code="invoice_viewer", name="Invoice Viewer")
        RolePermission.objects.create(role=viewer_role, permission=perm_view)
        UserRole.objects.create(user=self.viewer_user, role=viewer_role)

    def test_permissions_enforced(self):
        res = self.client.get("/api/v1/invoices/")
        self.assertEqual(res.status_code, 401)

        self.client.force_authenticate(user=self.viewer_user)
        res_list = self.client.get("/api/v1/invoices/")
        self.assertEqual(res_list.status_code, 200)

        res_create = self.client.post("/api/v1/invoices/", {"patient": str(self.patient.id)}, format="json")
        self.assertEqual(res_create.status_code, 403)

    def test_server_side_pricing_and_tax_calculation(self):
        self.client.force_authenticate(user=self.billing_user)
        payload = {
            "patient": str(self.patient.id),
            "visit": str(self.visit.id),
            "invoice_discount_amount": "10.00",
            "lines": [
                {
                    "service_catalog": str(self.service_consult.id),
                    "quantity": "2.00",
                    # Attempted client tampering: should be ignored in favor of ServiceCatalog.base_fee (500.00)
                    "unit_price": "1.00",
                    "discount_amount": "100.00",
                },
                {
                    "service_catalog": str(self.service_lab.id),
                    "quantity": "1.00",
                    "discount_amount": "0.00",
                },
            ],
        }
        res = self.client.post("/api/v1/invoices/", payload, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        data = res.data
        self.assertEqual(data["source_type"], "opd")
        self.assertEqual(data["status"], "draft")
        self.assertIsNone(data["invoice_number"])
        # Line 1: 2 * 500 = 1000, discount 100 => taxable 900, 18% tax = 162 => line_total = 1062.00
        # Line 2: 1 * 300 = 300, tax 0 => line_total = 300.00
        # Subtotal = 1300.00, discount_total = 100 + 10 = 110.00, tax_total = 162.00, grand_total = 1362 - 10 = 1352.00
        self.assertEqual(data["subtotal"], "1300.00")
        self.assertEqual(data["discount_total"], "110.00")
        self.assertEqual(data["tax_total"], "162.00")
        self.assertEqual(data["grand_total"], "1352.00")
        self.assertEqual(data["lines"][0]["unit_price"], "500.00")
        self.assertEqual(data["lines"][0]["tax_rate_snapshot"], "18.00")

    def test_source_allocation_validation(self):
        self.client.force_authenticate(user=self.billing_user)
        # Visit belonging to another patient is rejected
        res_wrong_patient = self.client.post(
            "/api/v1/invoices/",
            {"patient": str(self.other_patient.id), "visit": str(self.visit.id)},
            format="json",
        )
        self.assertEqual(res_wrong_patient.status_code, 400)

        # Both visit and admission_id rejected
        res_both = self.client.post(
            "/api/v1/invoices/",
            {
                "patient": str(self.patient.id),
                "visit": str(self.visit.id),
                "admission_id": str(uuid.uuid4()),
            },
            format="json",
        )
        self.assertEqual(res_both.status_code, 400)

        # IPD admission source works
        adm_id = str(uuid.uuid4())
        res_ipd = self.client.post(
            "/api/v1/invoices/",
            {"patient": str(self.patient.id), "admission_id": adm_id},
            format="json",
        )
        self.assertEqual(res_ipd.status_code, 201)
        self.assertEqual(res_ipd.data["source_type"], "ipd")
        self.assertEqual(res_ipd.data["admission_id"], adm_id)

    def test_post_numbering_idempotency_immutability_and_adjustments(self):
        self.client.force_authenticate(user=self.billing_user)
        create_res = self.client.post(
            "/api/v1/invoices/",
            {
                "patient": str(self.patient.id),
                "lines": [{"service_catalog": str(self.service_consult.id), "quantity": "1.00"}],
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, 201)
        invoice_id = create_res.data["id"]

        # Post with idempotency key
        post_res = self.client.post(
            f"/api/v1/invoices/{invoice_id}/post/",
            {"idempotency_key": "post-key-1"},
            format="json",
        )
        self.assertEqual(post_res.status_code, 200, post_res.data)
        self.assertEqual(post_res.data["status"], "posted")
        self.assertEqual(post_res.data["invoice_number"], "INV-2026-000001")
        self.assertEqual(post_res.data["grand_total"], "590.00")

        # Retrying with same idempotency key returns same invoice without incrementing sequence
        retry_res = self.client.post(
            f"/api/v1/invoices/{invoice_id}/post/",
            {"idempotency_key": "post-key-1"},
            format="json",
        )
        self.assertEqual(retry_res.status_code, 200)
        self.assertEqual(retry_res.data["invoice_number"], "INV-2026-000001")
        self.sequence.refresh_from_db()
        self.assertEqual(self.sequence.next_number, 2)

        # Duplicate post without matching key returns 409 Conflict
        dup_res = self.client.post(f"/api/v1/invoices/{invoice_id}/post/", {}, format="json")
        self.assertEqual(dup_res.status_code, 409)

        # Posted invoice is immutable via PATCH
        patch_res = self.client.patch(
            f"/api/v1/invoices/{invoice_id}/",
            {"notes": "Attempted edit"},
            format="json",
        )
        self.assertEqual(patch_res.status_code, 409)

        # Credit note reduces net_total
        cn_res = self.client.post(
            f"/api/v1/invoices/{invoice_id}/adjustments/",
            {"adjustment_type": "credit_note", "amount": "90.00", "reason": "Goodwill discount"},
            format="json",
        )
        self.assertEqual(cn_res.status_code, 201, cn_res.data)
        self.assertTrue(cn_res.data["adjustment_number"].startswith("CN-"))

        # Credit note exceeding remaining net_total (500.00) fails
        bad_cn = self.client.post(
            f"/api/v1/invoices/{invoice_id}/adjustments/",
            {"adjustment_type": "credit_note", "amount": "600.00", "reason": "Too high"},
            format="json",
        )
        self.assertEqual(bad_cn.status_code, 400)

        # Debit note increases net_total
        dn_res = self.client.post(
            f"/api/v1/invoices/{invoice_id}/adjustments/",
            {"adjustment_type": "debit_note", "amount": "50.00", "reason": "Additional consumable"},
            format="json",
        )
        self.assertEqual(dn_res.status_code, 201)

        inv = Invoice.objects.get(id=invoice_id)
        self.assertEqual(inv.net_total, Decimal("550.00"))

        # Voiding posted invoice issues a balancing credit note for remaining 550.00
        void_res = self.client.post(
            f"/api/v1/invoices/{invoice_id}/void/",
            {"reason": "Entered under wrong patient"},
            format="json",
        )
        self.assertEqual(void_res.status_code, 200)
        self.assertEqual(void_res.data["status"], "voided")
        self.assertEqual(void_res.data["net_total"], "0.00")
        self.assertEqual(InvoiceAdjustment.objects.filter(invoice=inv, adjustment_type="credit_note").count(), 2)
        self.assertTrue(AuditEvent.objects.filter(resource_type="invoice", action="invoice.posted").exists())
        self.assertTrue(AuditEvent.objects.filter(resource_type="invoice", action="invoice.voided").exists())

    def test_cannot_post_empty_invoice(self):
        self.client.force_authenticate(user=self.billing_user)
        create_res = self.client.post(
            "/api/v1/invoices/",
            {"patient": str(self.patient.id), "lines": []},
            format="json",
        )
        self.assertEqual(create_res.status_code, 201)
        post_res = self.client.post(f"/api/v1/invoices/{create_res.data['id']}/post/", {}, format="json")
        self.assertEqual(post_res.status_code, 400)

    def test_invoice_prefix_expands_date_placeholders(self):
        from django.utils import timezone

        self.sequence.prefix = "INV-{YYYY}-{MM}-{DD}-"
        self.sequence.next_number = 7
        self.sequence.save(update_fields=["prefix", "next_number"])

        self.client.force_authenticate(user=self.billing_user)
        create_res = self.client.post(
            "/api/v1/invoices/",
            {
                "patient": str(self.patient.id),
                "lines": [{"service_catalog": str(self.service_lab.id), "quantity": "1.00"}],
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, 201)
        post_res = self.client.post(f"/api/v1/invoices/{create_res.data['id']}/post/", {}, format="json")
        self.assertEqual(post_res.status_code, 200)

        today = timezone.localdate()
        expected = f"INV-{today.year:04d}-{today.month:02d}-{today.day:02d}-000007"
        self.assertEqual(post_res.data["invoice_number"], expected)
