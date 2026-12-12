from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.core.models import AuditEvent
from apps.ipd.services import create_admission
from apps.patients.models import Patient
from apps.settings_catalog.models import Bed, HospitalProfile, VitalSignDefinition, Ward

User = get_user_model()


class IPDVitalSignsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.hospital = HospitalProfile.objects.create(
            code="HOSP-VIT",
            legal_name="City Care Hospital",
            display_name="City Care",
        )
        self.ward = Ward.objects.create(hospital=self.hospital, name="ICU", ward_type="icu")
        self.bed = Bed.objects.create(ward=self.ward, bed_number="ICU-1", status="available")
        self.patient = Patient.objects.create(
            mrn="MRN-VIT1",
            legal_name="Deepak Nair",
            gender="male",
            age=50,
            phone="9876555555",
        )

        self.nurse = User.objects.create_user(username="vit_nurse", password="Password123!")
        p_view = Permission.objects.create(code="ipd.view", name="View IPD", module="ipd")
        p_manage = Permission.objects.create(code="ipd.manage", name="Manage IPD", module="ipd")
        role = Role.objects.create(code="vit_nurse", name="Vit Nurse")
        RolePermission.objects.create(role=role, permission=p_view)
        RolePermission.objects.create(role=role, permission=p_manage)
        UserRole.objects.create(user=self.nurse, role=role)

        self.admission = create_admission(
            patient_id=self.patient.id,
            bed_id=self.bed.id,
            actor=self.nurse,
        )

        self.def_temp = VitalSignDefinition.objects.create(
            code="temperature",
            label="Body Temperature",
            data_type="decimal",
            default_unit="C",
            allowed_units=["C", "F"],
            ucum_code="Cel",
            precision=1,
            min_value=Decimal("25.00"),
            max_value=Decimal("45.00"),
            loinc_code="8310-5",
        )
        self.def_bp = VitalSignDefinition.objects.create(
            code="bp",
            label="Blood Pressure",
            data_type="bp_pair",
            default_unit="mmHg",
            allowed_units=["mmHg"],
            ucum_code="mm[Hg]",
            precision=0,
            loinc_code="85354-9",
        )

    def test_record_preserve_historical_unit_amend_and_fhir(self):
        self.client.force_authenticate(user=self.nurse)

        # Invalid unit rejected
        bad_unit = self.client.post(
            f"/api/v1/ipd/admissions/{self.admission.id}/vitals/",
            {"vital_definition": str(self.def_temp.id), "value_numeric": "37.0", "unit": "K"},
            format="json",
        )
        self.assertEqual(bad_unit.status_code, 400)

        # Record temperature in C
        ok_temp = self.client.post(
            f"/api/v1/ipd/admissions/{self.admission.id}/vitals/",
            {"vital_definition": str(self.def_temp.id), "value_numeric": "37.5", "unit": "C"},
            format="json",
        )
        self.assertEqual(ok_temp.status_code, 201, ok_temp.data)
        vital_id = ok_temp.data["id"]

        # Change definition default_unit to F -> historical reading still preserves 'C'
        self.def_temp.default_unit = "F"
        self.def_temp.save(update_fields=["default_unit"])

        # Structured BP: systolic <= diastolic rejected
        bad_bp = self.client.post(
            f"/api/v1/ipd/admissions/{self.admission.id}/vitals/",
            {"vital_definition": str(self.def_bp.id), "systolic_value": "80", "diastolic_value": "120"},
            format="json",
        )
        self.assertEqual(bad_bp.status_code, 400)

        ok_bp = self.client.post(
            f"/api/v1/ipd/admissions/{self.admission.id}/vitals/",
            {"vital_definition": str(self.def_bp.id), "systolic_value": "120", "diastolic_value": "80"},
            format="json",
        )
        self.assertEqual(ok_bp.status_code, 201, ok_bp.data)

        # Amend temperature reading -> preserves previous value & unit
        amend_res = self.client.post(
            f"/api/v1/ipd/vitals/{vital_id}/amend/",
            {"value_numeric": "37.8", "reason": "Re-checked thermometer"},
            format="json",
        )
        self.assertEqual(amend_res.status_code, 200, amend_res.data)
        self.assertEqual(amend_res.data["unit_snapshot"], "C")
        self.assertEqual(len(amend_res.data["amendments"]), 1)
        self.assertEqual(amend_res.data["amendments"][0]["previous_unit"], "C")

        # FHIR Observation bundle
        fhir_res = self.client.get(f"/api/v1/ipd/admissions/{self.admission.id}/vitals/fhir/")
        self.assertEqual(fhir_res.status_code, 200)
        self.assertEqual(fhir_res.data["resourceType"], "Bundle")
        self.assertEqual(len(fhir_res.data["entry"]), 2)
        self.assertTrue(AuditEvent.objects.filter(action="ipd.vital_amended").exists())
