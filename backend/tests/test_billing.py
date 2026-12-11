import hashlib
import hmac
import json
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.billing.models import Payment, Receipt
from apps.core.models import AuditEvent
from apps.invoices.services import create_draft_invoice, post_invoice
from apps.patients.models import Patient
from apps.settings_catalog.models import (
    HospitalProfile,
    InvoiceSequence,
    PaymentMethod,
    ServiceCatalog,
)

User = get_user_model()


class BillingWorkflowTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.hospital = HospitalProfile.objects.create(
            code="HOSP-1",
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
        self.method_cash = PaymentMethod.objects.create(
            code="CASH",
            name="Cash",
            requires_reference=False,
        )
        self.method_upi = PaymentMethod.objects.create(
            code="UPI",
            name="UPI",
            requires_reference=True,
        )
        self.service_consult = ServiceCatalog.objects.create(
            code="CONS",
            name="Consultation",
            category="consultation",
            base_fee=Decimal("500.00"),
        )
        self.service_lab = ServiceCatalog.objects.create(
            code="LAB",
            name="Lab Test",
            category="lab",
            base_fee=Decimal("300.00"),
        )

        self.patient = Patient.objects.create(
            mrn="MRN-2001",
            legal_name="Meera Krishnan",
            gender="female",
            age=41,
            phone="9876500001",
        )

        self.cashier = User.objects.create_user(username="cashier", password="Password123!")
        self.approver = User.objects.create_user(username="finance_lead", password="Password123!")

        p_view = Permission.objects.create(code="billing.view", name="View Billing", module="billing")
        p_collect = Permission.objects.create(code="billing.collect", name="Collect Payments", module="billing")
        p_ref_req = Permission.objects.create(code="billing.refund_request", name="Request Refund", module="billing")
        p_ref_app = Permission.objects.create(code="billing.refund_approve", name="Approve Refund", module="billing")

        cashier_role = Role.objects.create(code="cashier_role", name="Cashier")
        for p in (p_view, p_collect, p_ref_req):
            RolePermission.objects.create(role=cashier_role, permission=p)
        UserRole.objects.create(user=self.cashier, role=cashier_role)

        approver_role = Role.objects.create(code="approver_role", name="Finance Approver")
        for p in (p_view, p_ref_app):
            RolePermission.objects.create(role=approver_role, permission=p)
        UserRole.objects.create(user=self.approver, role=approver_role)

        # Create two posted invoices: INV-1 (500.00) and INV-2 (300.00)
        d1 = create_draft_invoice(
            patient_id=self.patient.id,
            lines=[{"service_catalog": self.service_consult.id, "quantity": "1.00"}],
            actor=self.cashier,
        )
        self.inv1 = post_invoice(invoice_id=d1.id, actor=self.cashier)

        d2 = create_draft_invoice(
            patient_id=self.patient.id,
            lines=[{"service_catalog": self.service_lab.id, "quantity": "1.00"}],
            actor=self.cashier,
        )
        self.inv2 = post_invoice(invoice_id=d2.id, actor=self.cashier)

    def test_permissions_and_pci_rejection(self):
        res = self.client.get("/api/v1/billing/payments/")
        self.assertEqual(res.status_code, 401)

        self.client.force_authenticate(user=self.cashier)
        bad_pci = self.client.post(
            "/api/v1/billing/payments/",
            {
                "patient": str(self.patient.id),
                "payment_method": str(self.method_upi.id),
                "amount": "100.00",
                "external_reference": "TXN123",
                "card_number": "4111111111111111",
                "cvv": "123",
            },
            format="json",
        )
        self.assertEqual(bad_pci.status_code, 400)

    def test_split_payment_allocation_receipt_and_over_allocation_guard(self):
        self.client.force_authenticate(user=self.cashier)

        # Over-allocation exceeding payment amount (600 > 500) must fail
        over_pay = self.client.post(
            "/api/v1/billing/payments/",
            {
                "patient": str(self.patient.id),
                "payment_method": str(self.method_cash.id),
                "amount": "500.00",
                "idempotency_key": "pay-over-1",
                "allocations": [
                    {"invoice": str(self.inv1.id), "amount": "400.00"},
                    {"invoice": str(self.inv2.id), "amount": "200.00"},
                ],
            },
            format="json",
        )
        self.assertEqual(over_pay.status_code, 400)
        self.assertEqual(Payment.objects.count(), 0)

        # Valid split payment: 700.00 -> 500.00 to inv1, 200.00 to inv2
        ok_pay = self.client.post(
            "/api/v1/billing/payments/",
            {
                "patient": str(self.patient.id),
                "payment_method": str(self.method_cash.id),
                "amount": "700.00",
                "idempotency_key": "pay-split-1",
                "allocations": [
                    {"invoice": str(self.inv1.id), "amount": "500.00"},
                    {"invoice": str(self.inv2.id), "amount": "200.00"},
                ],
            },
            format="json",
        )
        self.assertEqual(ok_pay.status_code, 201, ok_pay.data)
        self.assertTrue(ok_pay.data["receipt_number"].startswith("RCP-"))
        self.assertEqual(ok_pay.data["allocated_amount"], "700.00")
        self.assertEqual(ok_pay.data["unallocated_amount"], "0.00")

        # Patient balance reconciles: total_billed 800, total_allocated 700, outstanding 100
        bal = self.client.get(f"/api/v1/billing/patients/{self.patient.id}/balance/")
        self.assertEqual(bal.status_code, 200)
        self.assertEqual(bal.data["total_billed"], "800.00")
        self.assertEqual(bal.data["total_allocated"], "700.00")
        self.assertEqual(bal.data["outstanding_balance"], "100.00")

        # Cannot overpay inv2 (remaining balance is 100.00, trying 150.00)
        over_inv = self.client.post(
            "/api/v1/billing/payments/",
            {
                "patient": str(self.patient.id),
                "payment_method": str(self.method_cash.id),
                "amount": "150.00",
                "idempotency_key": "pay-over-inv-1",
                "allocations": [{"invoice": str(self.inv2.id), "amount": "150.00"}],
            },
            format="json",
        )
        self.assertEqual(over_inv.status_code, 400)

    def test_authenticated_idempotent_callback(self):
        payload = {
            "patient": str(self.patient.id),
            "payment_method": str(self.method_upi.id),
            "amount": "100.00",
            "external_reference": "UPI-REF-999",
            "idempotency_key": "cb-unique-1",
            "allocations": [{"invoice": str(self.inv2.id), "amount": "100.00"}],
        }
        raw_body = json.dumps(payload).encode("utf-8")

        # Missing signature -> 401
        res_unauth = self.client.post(
            "/api/v1/billing/payments/callback/",
            data=raw_body,
            content_type="application/json",
        )
        self.assertIn(res_unauth.status_code, (401, 403))

        # Valid HMAC-SHA256 signature -> 201
        sig = hmac.new(
            settings.PAYMENT_WEBHOOK_SECRET.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()

        res_ok = self.client.post(
            "/api/v1/billing/payments/callback/",
            data=raw_body,
            content_type="application/json",
            HTTP_X_WEBHOOK_SIGNATURE=f"sha256={sig}",
        )
        self.assertEqual(res_ok.status_code, 201, res_ok.data)
        self.assertFalse(res_ok.data["duplicate"])

        # Duplicate callback -> 200 and no new payment/receipt
        res_dup = self.client.post(
            "/api/v1/billing/payments/callback/",
            data=raw_body,
            content_type="application/json",
            HTTP_X_WEBHOOK_SIGNATURE=sig,
        )
        self.assertEqual(res_dup.status_code, 200)
        self.assertTrue(res_dup.data["duplicate"])
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(Receipt.objects.count(), 1)

    def test_refund_workflow_and_daily_summary(self):
        self.client.force_authenticate(user=self.cashier)
        pay_res = self.client.post(
            "/api/v1/billing/payments/",
            {
                "patient": str(self.patient.id),
                "payment_method": str(self.method_cash.id),
                "amount": "500.00",
                "idempotency_key": "pay-ref-test-1",
                "allocations": [{"invoice": str(self.inv1.id), "amount": "500.00"}],
            },
            format="json",
        )
        self.assertEqual(pay_res.status_code, 201)
        payment_id = pay_res.data["id"]

        # Cashier requests refund
        ref_res = self.client.post(
            "/api/v1/billing/refunds/",
            {"payment": payment_id, "amount": "200.00", "reason": "Overcharged service"},
            format="json",
        )
        self.assertEqual(ref_res.status_code, 201, ref_res.data)
        refund_id = ref_res.data["id"]

        # Cashier cannot approve refund (403)
        forbidden = self.client.post(f"/api/v1/billing/refunds/{refund_id}/approve/", {}, format="json")
        self.assertEqual(forbidden.status_code, 403)

        # Finance approver approves refund
        self.client.force_authenticate(user=self.approver)
        app_res = self.client.post(f"/api/v1/billing/refunds/{refund_id}/approve/", {}, format="json")
        self.assertEqual(app_res.status_code, 200, app_res.data)
        self.assertEqual(app_res.data["status"], "processed")

        # Daily collection summary reconciles: 500 collected - 200 refunded = 300 net
        summary = self.client.get("/api/v1/billing/daily-summary/")
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.data["gross_collected"], "500.00")
        self.assertEqual(summary.data["refunds_processed"], "200.00")
        self.assertEqual(summary.data["net_collected"], "300.00")
        self.assertTrue(AuditEvent.objects.filter(action="billing.refund_approved").exists())
