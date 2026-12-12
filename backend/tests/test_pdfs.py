from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.billing.services import collect_payment, request_refund
from apps.invoices.services import create_draft_invoice, create_invoice_adjustment, post_invoice
from apps.patients.models import Patient
from apps.settings_catalog.models import (
    HospitalProfile,
    InvoiceSequence,
    PaymentMethod,
    ServiceCatalog,
    TaxCode,
)

User = get_user_model()


class DocumentPdfTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.hospital = HospitalProfile.objects.create(
            code="HOSP-PDF",
            legal_name="City Care Hospital Pvt Ltd",
            display_name="City Care",
            gstin="29AABCU9603R1ZM",
            address="100 MG Road, Bengaluru",
            pdf_footer_text="Subject to Bengaluru jurisdiction.",
        )
        self.seq = InvoiceSequence.objects.create(
            hospital=self.hospital,
            financial_year="2026-27",
            prefix="INV26-",
            next_number=1,
            is_active=True,
        )
        self.tax18 = TaxCode.objects.create(code="GST18", name="GST 18%", rate_percent=Decimal("18.00"))
        self.svc_taxed = ServiceCatalog.objects.create(
            code="PROC-1",
            name="Diagnostic Procedure",
            category="procedure",
            base_fee=Decimal("100.00"),
            tax_code=self.tax18,
        )
        self.svc_exempt = ServiceCatalog.objects.create(
            code="CONS-EX",
            name="Exempt Consultation",
            category="consultation",
            base_fee=Decimal("200.00"),
        )
        self.method_cash = PaymentMethod.objects.create(code="CASH", name="Cash", requires_reference=False)
        self.patient = Patient.objects.create(
            mrn="MRN-PDF1",
            legal_name="Anitha Rao",
            gender="female",
            age=28,
            phone="9876577777",
        )

        self.user = User.objects.create_user(username="pdf_user", password="Password123!")
        self.no_perm_user = User.objects.create_user(username="pdf_noperm", password="Password123!")
        role = Role.objects.create(code="pdf_role", name="PDF Role")
        for code, mod in (("invoices.view", "invoices"), ("billing.view", "billing")):
            p, _ = Permission.objects.get_or_create(code=code, defaults={"name": code, "module": mod})
            RolePermission.objects.create(role=role, permission=p)
        UserRole.objects.create(user=self.user, role=role)

    def test_invoice_tax_vs_bill_of_supply_multipage_reprint_and_receipt_pdfs(self):
        # 1. Create multipage taxed invoice (55 lines -> spans 2+ A4 pages)
        lines = [{"service_catalog": self.svc_taxed.id, "quantity": "1.00"} for _ in range(55)]
        d_tax = create_draft_invoice(patient_id=self.patient.id, lines=lines, actor=self.user)
        inv_tax = post_invoice(invoice_id=d_tax.id, actor=self.user)

        # Unauthenticated & unauthorized denied
        self.assertEqual(self.client.get(f"/api/v1/invoices/{inv_tax.id}/pdf/").status_code, 401)
        self.client.force_authenticate(user=self.no_perm_user)
        self.assertEqual(self.client.get(f"/api/v1/invoices/{inv_tax.id}/pdf/").status_code, 403)

        # Authorized TAX INVOICE PDF (multipage + reprint)
        self.client.force_authenticate(user=self.user)
        res = self.client.get(f"/api/v1/invoices/{inv_tax.id}/pdf/?reprint=1")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Content-Type"], "application/pdf")
        self.assertTrue(res.content.startswith(b"%PDF-1.4"))
        self.assertIn(b"TAX INVOICE \\(REPRINT\\)", res.content)
        self.assertIn(b"Page 1 of 2", res.content)
        self.assertIn(b"Page 2 of 2", res.content)

        # 2. Zero-tax invoice with GSTIN -> BILL OF SUPPLY
        d_ex = create_draft_invoice(
            patient_id=self.patient.id,
            lines=[{"service_catalog": self.svc_exempt.id, "quantity": "1.00"}],
            actor=self.user,
        )
        inv_ex = post_invoice(invoice_id=d_ex.id, actor=self.user)
        res_ex = self.client.get(f"/api/v1/invoices/{inv_ex.id}/pdf/")
        self.assertEqual(res_ex.status_code, 200)
        self.assertIn(b"BILL OF SUPPLY", res_ex.content)

        # 3. Credit note PDF
        adj = create_invoice_adjustment(
            invoice_id=inv_ex.id,
            adjustment_type="credit_note",
            amount=Decimal("50.00"),
            reason="Partial discount",
            actor=self.user,
        )
        res_adj = self.client.get(f"/api/v1/invoices/{inv_ex.id}/adjustments/{adj.id}/pdf/")
        self.assertEqual(res_adj.status_code, 200)
        self.assertIn(b"CREDIT NOTE", res_adj.content)

        # 4. Payment receipt PDF & Advance voucher PDF & Refund PDF
        pay, _ = collect_payment(
            patient_id=self.patient.id,
            payment_method_id=self.method_cash.id,
            amount=Decimal("500.00"),
            idempotency_key="pdf-pay-1",
            allocations=[{"invoice": inv_ex.id, "amount": Decimal("150.00")}],
            actor=self.user,
        )
        res_rcp = self.client.get(f"/api/v1/billing/payments/{pay.id}/pdf/")
        self.assertEqual(res_rcp.status_code, 200)
        self.assertIn(b"PAYMENT RECEIPT", res_rcp.content)

        res_adv = self.client.get(f"/api/v1/billing/payments/{pay.id}/pdf/?advance_voucher=1")
        self.assertEqual(res_adv.status_code, 200)
        self.assertIn(b"ADVANCE RECEIPT VOUCHER", res_adv.content)

        ref = request_refund(payment_id=pay.id, amount=Decimal("100.00"), reason="Excess advance", actor=self.user)
        res_ref = self.client.get(f"/api/v1/billing/refunds/{ref.id}/pdf/")
        self.assertEqual(res_ref.status_code, 200)
        self.assertIn(b"REFUND VOUCHER", res_ref.content)
