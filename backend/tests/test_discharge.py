from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.billing.services import collect_payment
from apps.core.models import AuditEvent
from apps.discharge.models import DischargeAmendment
from apps.invoices.services import post_invoice
from apps.ipd.models import BedAssignment
from apps.ipd.services import capture_daily_charge, create_admission
from apps.patients.models import Patient
from apps.settings_catalog.models import (
    Bed,
    HospitalProfile,
    InvoiceSequence,
    PaymentMethod,
    ServiceCatalog,
    Ward,
)

User = get_user_model()


class DischargeWorkflowTests(TestCase):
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
        self.ward = Ward.objects.create(hospital=self.hospital, name="ICU", ward_type="icu")
        self.bed = Bed.objects.create(ward=self.ward, bed_number="ICU-1", status="available")
        self.method_cash = PaymentMethod.objects.create(code="CASH", name="Cash", requires_reference=False)
        self.service_bed = ServiceCatalog.objects.create(
            code="BED-ICU",
            name="ICU Bed Charge",
            category="bed_charge",
            base_fee=Decimal("4000.00"),
        )
        self.patient = Patient.objects.create(
            mrn="MRN-4001",
            legal_name="Suresh Menon",
            gender="male",
            age=60,
            phone="9876500021",
        )

        self.planner = User.objects.create_user(username="dis_planner", password="Password123!")
        self.authorizer = User.objects.create_user(username="dis_auth", password="Password123!")

        p_view = Permission.objects.create(code="discharge.view", name="View Discharge", module="discharge")
        p_manage = Permission.objects.create(code="discharge.manage", name="Manage Discharge", module="discharge")
        p_auth = Permission.objects.create(code="discharge.authorize", name="Authorize Discharge", module="discharge")

        planner_role = Role.objects.create(code="dis_planner", name="Discharge Planner")
        RolePermission.objects.create(role=planner_role, permission=p_view)
        RolePermission.objects.create(role=planner_role, permission=p_manage)
        UserRole.objects.create(user=self.planner, role=planner_role)

        auth_role = Role.objects.create(code="dis_auth", name="Discharge Authorizer")
        for p in (p_view, p_manage, p_auth):
            RolePermission.objects.create(role=auth_role, permission=p)
        UserRole.objects.create(user=self.authorizer, role=auth_role)

        self.admission = create_admission(
            patient_id=self.patient.id,
            bed_id=self.bed.id,
            actor=self.planner,
        )
        capture_daily_charge(
            admission_id=self.admission.id,
            service_catalog_id=self.service_bed.id,
            quantity=Decimal("1.00"),
            actor=self.planner,
        )

    def test_discharge_authorization_clearances_bed_release_and_amendments(self):
        self.client.force_authenticate(user=self.planner)

        # Create discharge plan
        create_res = self.client.post(
            "/api/v1/discharges/",
            {
                "admission": str(self.admission.id),
                "summary": "Patient stabilized after 24h observation.",
                "instructions": "Take prescribed medication and rest.",
                "require_financial_clearance": True,
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, 201, create_res.data)
        discharge_id = create_res.data["id"]

        # Planner without discharge.authorize cannot complete discharge (403)
        unauth_complete = self.client.post(f"/api/v1/discharges/{discharge_id}/complete/", {}, format="json")
        self.assertEqual(unauth_complete.status_code, 403)

        # Authorizer cannot complete while clearances & unbilled charges are incomplete (400)
        self.client.force_authenticate(user=self.authorizer)
        incomplete_res = self.client.post(f"/api/v1/discharges/{discharge_id}/complete/", {}, format="json")
        self.assertEqual(incomplete_res.status_code, 400)

        # Generate final IPD invoice from captured charges, post it, and settle payment
        inv_res = self.client.post(
            f"/api/v1/discharges/{discharge_id}/generate-final-invoice/",
            {},
            format="json",
        )
        self.assertEqual(inv_res.status_code, 201, inv_res.data)
        posted_inv = post_invoice(invoice_id=inv_res.data["id"], actor=self.authorizer)
        collect_payment(
            patient_id=self.patient.id,
            payment_method_id=self.method_cash.id,
            amount=Decimal("4000.00"),
            idempotency_key="dis-pay-1",
            allocations=[{"invoice": posted_inv.id, "amount": Decimal("4000.00")}],
            actor=self.authorizer,
        )

        # Update clearances
        patch_res = self.client.patch(
            f"/api/v1/discharges/{discharge_id}/",
            {"clinical_cleared": True, "financial_cleared": True, "pharmacy_cleared": True},
            format="json",
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.data["status"], "ready")

        # Complete discharge -> bed released atomically
        complete_res = self.client.post(f"/api/v1/discharges/{discharge_id}/complete/", {}, format="json")
        self.assertEqual(complete_res.status_code, 200, complete_res.data)
        self.assertEqual(complete_res.data["status"], "completed")

        self.bed.refresh_from_db()
        self.admission.refresh_from_db()
        self.assertEqual(self.bed.status, "available")
        self.assertEqual(self.admission.status, "discharged")
        self.assertIsNone(self.admission.current_bed)
        self.assertEqual(BedAssignment.objects.filter(admission=self.admission, end_at__isnull=True).count(), 0)

        # Repeat discharge prevented (409)
        repeat_res = self.client.post(f"/api/v1/discharges/{discharge_id}/complete/", {}, format="json")
        self.assertEqual(repeat_res.status_code, 409)

        # Direct PATCH after completion blocked (409)
        blocked_patch = self.client.patch(
            f"/api/v1/discharges/{discharge_id}/",
            {"summary": "Overwrite attempt"},
            format="json",
        )
        self.assertEqual(blocked_patch.status_code, 409)

        # Amendment workflow preserves v1 and creates v2
        amend_res = self.client.post(
            f"/api/v1/discharges/{discharge_id}/amend/",
            {
                "summary": "Patient stabilized; follow-up ECG normal.",
                "instructions": "Take prescribed medication, rest, and return in 7 days.",
                "reason": "Added final ECG note",
            },
            format="json",
        )
        self.assertEqual(amend_res.status_code, 201, amend_res.data)
        self.assertEqual(amend_res.data["version_number"], 2)
        self.assertEqual(DischargeAmendment.objects.filter(discharge_id=discharge_id).count(), 2)
        self.assertTrue(AuditEvent.objects.filter(action="discharge.completed").exists())
        self.assertTrue(AuditEvent.objects.filter(action="discharge.amended").exists())
