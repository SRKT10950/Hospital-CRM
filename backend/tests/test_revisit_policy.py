from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.core.models import AuditEvent
from apps.opd.services import finalize_encounter, start_encounter_from_visit
from apps.patients.models import Patient
from apps.reception.models import Visit
from apps.settings_catalog.models import Department, DoctorProfile, HospitalProfile

User = get_user_model()


class FreeRevisitPolicyTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.hospital = HospitalProfile.objects.create(
            code="HOSP-RV",
            legal_name="City Care Hospital",
            display_name="City Care",
            timezone="Asia/Kolkata",
        )
        self.dept = Department.objects.create(hospital=self.hospital, code="GEN", name="General")
        self.doc_user = User.objects.create_user(username="rv_doc", password="Password123!")
        self.doc2_user = User.objects.create_user(username="rv_doc2", password="Password123!")
        self.mgr_user = User.objects.create_user(username="rv_mgr", password="Password123!")

        p_opd_v = Permission.objects.create(code="opd.view", name="OPD View", module="opd")
        p_opd_m = Permission.objects.create(code="opd.manage", name="OPD Manage", module="opd")
        p_opd_all = Permission.objects.create(code="opd.manage_all", name="OPD Manage All", module="opd")
        p_ovr = Permission.objects.create(code="opd.override_fee", name="Override Fee", module="opd")

        doc_role = Role.objects.create(code="rv_doc", name="RV Doc")
        for p in (p_opd_v, p_opd_m):
            RolePermission.objects.create(role=doc_role, permission=p)
        UserRole.objects.create(user=self.doc_user, role=doc_role)

        mgr_role = Role.objects.create(code="rv_mgr", name="RV Mgr")
        for p in (p_opd_v, p_opd_m, p_opd_all, p_ovr):
            RolePermission.objects.create(role=mgr_role, permission=p)
        UserRole.objects.create(user=self.mgr_user, role=mgr_role)

        self.doctor1 = DoctorProfile.objects.create(
            user=self.doc_user,
            department=self.dept,
            staff_code="DOC-RV1",
            full_name="Dr. Meena",
            consultation_fee=Decimal("600.00"),
            revisit_duration=7,
            revisit_unit="days",
            revisit_policy_version=2,
        )
        self.doctor2 = DoctorProfile.objects.create(
            user=self.doc2_user,
            department=self.dept,
            staff_code="DOC-RV2",
            full_name="Dr. Raj",
            consultation_fee=Decimal("500.00"),
            revisit_duration=7,
            revisit_unit="days",
        )
        self.patient = Patient.objects.create(
            mrn="MRN-RV1",
            legal_name="Sita Devi",
            gender="female",
            age=40,
            phone="9876544444",
        )

    def test_inclusive_boundary_same_doctor_anchor_and_override(self):
        base_time = timezone.now() - timedelta(days=10)

        # 1. Qualifying paid consultation finalized 10 days ago? Wait: test day 0, day 7 (free), day 8 (paid).
        # Let's anchor at base_time (10 days ago)
        v1 = Visit.objects.create(
            patient=self.patient,
            visit_number="VIS-RV-1",
            visit_date=base_time.date(),
            token_number=1,
            department=self.dept,
            assigned_doctor=self.doctor1,
            check_in_at=base_time,
        )
        e1 = start_encounter_from_visit(visit_id=v1.id, actor=self.doc_user)
        self.assertFalse(e1.is_free_revisit)
        self.assertEqual(e1.effective_consultation_fee, Decimal("600.00"))
        e1 = finalize_encounter(encounter=e1, actor=self.doc_user)
        e1.finalized_at = base_time
        e1.save(update_fields=["finalized_at"])

        # 2. Revisit on exact inclusive boundary (Day 7 from base_time) -> FREE
        day7 = base_time + timedelta(days=7)
        v2 = Visit.objects.create(
            patient=self.patient,
            visit_number="VIS-RV-2",
            visit_date=day7.date(),
            token_number=2,
            department=self.dept,
            assigned_doctor=self.doctor1,
            check_in_at=day7,
        )
        e2 = start_encounter_from_visit(visit_id=v2.id, actor=self.doc_user)
        self.assertTrue(e2.is_free_revisit)
        self.assertEqual(e2.original_consultation_fee, Decimal("600.00"))
        self.assertEqual(e2.revisit_waiver_amount, Decimal("600.00"))
        self.assertEqual(e2.effective_consultation_fee, Decimal("0.00"))
        self.assertEqual(e2.revisit_policy_version, 2)
        self.assertEqual(e2.anchor_encounter_id, e1.id)
        e2 = finalize_encounter(encounter=e2, actor=self.doc_user)
        e2.finalized_at = day7
        e2.save(update_fields=["finalized_at"])

        # 3. Revisit on Day 8 from e1 (even though free e2 was on Day 7, free revisit does NOT re-anchor!) -> PAID
        day8 = base_time + timedelta(days=8)
        v3 = Visit.objects.create(
            patient=self.patient,
            visit_number="VIS-RV-3",
            visit_date=day8.date(),
            token_number=3,
            department=self.dept,
            assigned_doctor=self.doctor1,
            check_in_at=day8,
        )
        e3 = start_encounter_from_visit(visit_id=v3.id, actor=self.doc_user)
        self.assertFalse(e3.is_free_revisit)
        self.assertEqual(e3.effective_consultation_fee, Decimal("600.00"))

        # 4. Different doctor on Day 2 -> NOT free
        day2 = base_time + timedelta(days=2)
        v4 = Visit.objects.create(
            patient=self.patient,
            visit_number="VIS-RV-4",
            visit_date=day2.date(),
            token_number=4,
            department=self.dept,
            assigned_doctor=self.doctor2,
            check_in_at=day2,
        )
        e4 = start_encounter_from_visit(visit_id=v4.id, actor=self.doc2_user)
        self.assertFalse(e4.is_free_revisit)
        self.assertEqual(e4.effective_consultation_fee, Decimal("500.00"))

        # 5. Fee override: doctor without opd.override_fee denied (403); manager succeeds
        self.client.force_authenticate(user=self.doc_user)
        denied = self.client.post(
            f"/api/v1/opd/encounters/{e3.id}/fee-override/",
            {"effective_consultation_fee": "0.00", "reason": "Courtesy"},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        self.client.force_authenticate(user=self.mgr_user)
        ok = self.client.post(
            f"/api/v1/opd/encounters/{e3.id}/fee-override/",
            {"effective_consultation_fee": "0.00", "reason": "Senior citizen courtesy"},
            format="json",
        )
        self.assertEqual(ok.status_code, 200, ok.data)
        self.assertEqual(ok.data["effective_consultation_fee"], "0.00")
        self.assertEqual(ok.data["fee_override_reason"], "Senior citizen courtesy")
        self.assertTrue(AuditEvent.objects.filter(action="opd.fee_overridden").exists())
