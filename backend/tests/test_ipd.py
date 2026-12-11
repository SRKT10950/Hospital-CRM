from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.core.models import AuditEvent
from apps.ipd.models import BedAssignment, IPDTransfer
from apps.patients.models import Patient
from apps.settings_catalog.models import (
    Bed,
    Department,
    DoctorProfile,
    HospitalProfile,
    ServiceCatalog,
    Ward,
)

User = get_user_model()


class IPDWorkflowTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.hospital = HospitalProfile.objects.create(
            code="HOSP-1",
            legal_name="City Care Hospital Pvt Ltd",
            display_name="City Care Hospital",
            currency="INR",
        )
        self.dept = Department.objects.create(hospital=self.hospital, code="MED", name="Medicine")
        self.doctor = DoctorProfile.objects.create(
            department=self.dept,
            staff_code="DOC-10",
            full_name="Dr. Ananya Rao",
            consultation_fee=Decimal("600.00"),
        )
        self.ward_gen = Ward.objects.create(hospital=self.hospital, name="General Ward A", ward_type="general")
        self.bed1 = Bed.objects.create(ward=self.ward_gen, bed_number="G-01", status="available")
        self.bed2 = Bed.objects.create(ward=self.ward_gen, bed_number="G-02", status="available")
        self.bed_maint = Bed.objects.create(ward=self.ward_gen, bed_number="G-03", status="maintenance")

        self.service_bed = ServiceCatalog.objects.create(
            code="BED-GEN",
            name="General Ward Bed Charge",
            category="bed_charge",
            base_fee=Decimal("1500.00"),
        )

        self.patient1 = Patient.objects.create(
            mrn="MRN-3001",
            legal_name="Rohan Verma",
            gender="male",
            age=52,
            phone="9876500011",
        )
        self.patient2 = Patient.objects.create(
            mrn="MRN-3002",
            legal_name="Kavita Joshi",
            gender="female",
            age=47,
            phone="9876500012",
        )

        self.nurse = User.objects.create_user(username="ipd_nurse", password="Password123!")
        self.viewer = User.objects.create_user(username="ipd_viewer", password="Password123!")

        p_view = Permission.objects.create(code="ipd.view", name="View IPD", module="ipd")
        p_manage = Permission.objects.create(code="ipd.manage", name="Manage IPD", module="ipd")

        nurse_role = Role.objects.create(code="ipd_nurse", name="IPD Nurse")
        RolePermission.objects.create(role=nurse_role, permission=p_view)
        RolePermission.objects.create(role=nurse_role, permission=p_manage)
        UserRole.objects.create(user=self.nurse, role=nurse_role)

        viewer_role = Role.objects.create(code="ipd_viewer", name="IPD Viewer")
        RolePermission.objects.create(role=viewer_role, permission=p_view)
        UserRole.objects.create(user=self.viewer, role=viewer_role)

    def test_permissions_enforced(self):
        res = self.client.get("/api/v1/ipd/admissions/")
        self.assertEqual(res.status_code, 401)

        self.client.force_authenticate(user=self.viewer)
        self.assertEqual(self.client.get("/api/v1/ipd/admissions/").status_code, 200)
        res_create = self.client.post(
            "/api/v1/ipd/admissions/",
            {"patient": str(self.patient1.id)},
            format="json",
        )
        self.assertEqual(res_create.status_code, 403)

    def test_admission_bed_allocation_double_occupancy_prevention_and_transfer(self):
        self.client.force_authenticate(user=self.nurse)

        # Request admission (without bed yet)
        req_res = self.client.post(
            "/api/v1/ipd/admissions/",
            {
                "patient": str(self.patient1.id),
                "admitting_doctor": str(self.doctor.id),
                "admission_source": "opd",
                "reason_for_admission": "Observation",
            },
            format="json",
        )
        self.assertEqual(req_res.status_code, 201, req_res.data)
        self.assertEqual(req_res.data["status"], "requested")
        self.assertTrue(req_res.data["admission_number"].startswith("ADM-"))
        adm_id = req_res.data["id"]

        # Confirm admission onto bed1
        conf_res = self.client.post(
            f"/api/v1/ipd/admissions/{adm_id}/confirm/",
            {"bed": str(self.bed1.id)},
            format="json",
        )
        self.assertEqual(conf_res.status_code, 200, conf_res.data)
        self.assertEqual(conf_res.data["status"], "admitted")
        self.bed1.refresh_from_db()
        self.assertEqual(self.bed1.status, "occupied")

        # Attempt to admit patient2 onto already-occupied bed1 -> 409 Conflict
        dup_bed = self.client.post(
            "/api/v1/ipd/admissions/",
            {"patient": str(self.patient2.id), "bed": str(self.bed1.id)},
            format="json",
        )
        self.assertEqual(dup_bed.status_code, 409)

        # Attempt to admit patient2 onto maintenance bed -> 409 Conflict
        maint_bed = self.client.post(
            "/api/v1/ipd/admissions/",
            {"patient": str(self.patient2.id), "bed": str(self.bed_maint.id)},
            format="json",
        )
        self.assertEqual(maint_bed.status_code, 409)

        # Transfer patient1 from bed1 to bed2
        tr_res = self.client.post(
            f"/api/v1/ipd/admissions/{adm_id}/transfer/",
            {"to_bed": str(self.bed2.id), "reason": "Moved closer to nursing station"},
            format="json",
        )
        self.assertEqual(tr_res.status_code, 200, tr_res.data)
        self.bed1.refresh_from_db()
        self.bed2.refresh_from_db()
        self.assertEqual(self.bed1.status, "available")
        self.assertEqual(self.bed2.status, "occupied")
        self.assertEqual(IPDTransfer.objects.filter(admission_id=adm_id).count(), 1)
        self.assertEqual(BedAssignment.objects.filter(admission_id=adm_id, end_at__isnull=True).count(), 1)

        # Capture daily charge
        chg_res = self.client.post(
            f"/api/v1/ipd/admissions/{adm_id}/charges/",
            {"service_catalog": str(self.service_bed.id), "quantity": "2.00"},
            format="json",
        )
        self.assertEqual(chg_res.status_code, 201, chg_res.data)
        self.assertEqual(chg_res.data["unit_price_snapshot"], "1500.00")
        self.assertEqual(chg_res.data["line_total"], "3000.00")

        # Mark discharge-ready
        dr_res = self.client.post(f"/api/v1/ipd/admissions/{adm_id}/discharge-ready/", {}, format="json")
        self.assertEqual(dr_res.status_code, 200)
        self.assertEqual(dr_res.data["status"], "discharge_ready")
        self.assertTrue(AuditEvent.objects.filter(action="ipd.bed_transferred").exists())
        self.assertTrue(AuditEvent.objects.filter(action="ipd.discharge_ready").exists())

        # Ward availability reflects bed1 available, bed2 occupied
        avail_res = self.client.get("/api/v1/ipd/beds/availability/")
        self.assertEqual(avail_res.status_code, 200)
        self.assertEqual(avail_res.data["results"][0]["available_count"], 1)
        self.assertEqual(avail_res.data["results"][0]["occupied_count"], 1)
