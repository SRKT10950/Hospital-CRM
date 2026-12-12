"""Serializers for OPD Encounters."""
from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from apps.opd.models import ClinicalNoteVersion, ClinicalObservation, OPDEncounter
from apps.reception.models import Visit

OBSERVATION_RANGES = {
    "bp_systolic": (Decimal("40"), Decimal("300")),
    "bp_diastolic": (Decimal("20"), Decimal("200")),
    "heart_rate": (Decimal("20"), Decimal("300")),
    "temperature_c": (Decimal("25"), Decimal("45")),
    "spo2": (Decimal("0"), Decimal("100")),
    "respiratory_rate": (Decimal("4"), Decimal("80")),
    "weight_kg": (Decimal("0.3"), Decimal("500")),
    "height_cm": (Decimal("20"), Decimal("300")),
}


class ClinicalObservationSerializer(serializers.ModelSerializer):
    recorded_by_username = serializers.CharField(source="recorded_by.username", read_only=True)

    class Meta:
        model = ClinicalObservation
        fields = ["id", "code", "value", "unit", "observed_at", "recorded_by_username"]
        read_only_fields = ["id", "observed_at", "recorded_by_username"]

    def validate(self, attrs):
        code = attrs.get("code")
        value = attrs.get("value")
        if code in OBSERVATION_RANGES and value is not None:
            low, high = OBSERVATION_RANGES[code]
            if value < low or value > high:
                raise serializers.ValidationError({"value": f"Value for {code} must be between {low} and {high}."})
        return attrs


class ClinicalNoteVersionSerializer(serializers.ModelSerializer):
    author_username = serializers.CharField(source="author.username", read_only=True)

    class Meta:
        model = ClinicalNoteVersion
        fields = [
            "id",
            "version_number",
            "content",
            "diagnosis_summary",
            "is_amendment",
            "amendment_reason",
            "author_username",
            "is_finalized",
            "created_at",
        ]
        read_only_fields = fields


class OPDEncounterCreateSerializer(serializers.Serializer):
    visit = serializers.UUIDField()
    doctor = serializers.UUIDField(required=False, allow_null=True)
    chief_complaint = serializers.CharField(required=False, allow_blank=True, default="")


class OPDEncounterUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = OPDEncounter
        fields = [
            "doctor",
            "chief_complaint",
            "clinical_notes",
            "diagnosis_summary",
            "follow_up_at",
            "follow_up_plan",
            "allergies_snapshot",
            "orders_notes",
        ]


class OPDEncounterDetailSerializer(serializers.ModelSerializer):
    visit_number = serializers.CharField(source="visit.visit_number", read_only=True)
    visit_date = serializers.DateField(source="visit.visit_date", read_only=True)
    department_name = serializers.CharField(source="visit.department.name", read_only=True)
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    patient_name = serializers.CharField(source="patient.legal_name", read_only=True)
    patient_age = serializers.IntegerField(source="patient.age", read_only=True)
    patient_gender = serializers.CharField(source="patient.gender", read_only=True)
    patient_blood_group = serializers.CharField(source="patient.blood_group", read_only=True, allow_blank=True)
    patient_phone = serializers.CharField(source="patient.phone", read_only=True)
    doctor_name = serializers.CharField(source="doctor.full_name", read_only=True, default="")
    observations = ClinicalObservationSerializer(many=True, read_only=True)
    note_versions = ClinicalNoteVersionSerializer(many=True, read_only=True)

    class Meta:
        model = OPDEncounter
        fields = [
            "id",
            "visit",
            "visit_number",
            "visit_date",
            "department_name",
            "patient",
            "patient_mrn",
            "patient_name",
            "patient_age",
            "patient_gender",
            "patient_blood_group",
            "patient_phone",
            "doctor",
            "doctor_name",
            "chief_complaint",
            "clinical_notes",
            "diagnosis_summary",
            "follow_up_at",
            "follow_up_plan",
            "allergies_snapshot",
            "orders_notes",
            "original_consultation_fee",
            "revisit_waiver_amount",
            "effective_consultation_fee",
            "is_free_revisit",
            "revisit_policy_version",
            "anchor_encounter",
            "fee_override_reason",
            "status",
            "finalized_at",
            "observations",
            "note_versions",
            "version",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class OPDEncounterAmendSerializer(serializers.Serializer):
    content = serializers.CharField(allow_blank=False, trim_whitespace=True)
    diagnosis_summary = serializers.CharField(required=False, allow_blank=True, default="")
    amendment_reason = serializers.CharField(max_length=1000, allow_blank=False, trim_whitespace=True)


class OPDFeeOverrideSerializer(serializers.Serializer):
    effective_consultation_fee = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.00"))
    reason = serializers.CharField(max_length=255, allow_blank=False, trim_whitespace=True)


class OPDQueueItemSerializer(serializers.ModelSerializer):
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    patient_name = serializers.CharField(source="patient.legal_name", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    doctor_name = serializers.CharField(source="assigned_doctor.full_name", read_only=True, default="")
    encounter_id = serializers.SerializerMethodField()
    encounter_status = serializers.SerializerMethodField()
    waiting_minutes = serializers.SerializerMethodField()
    appointment_scheduled_at = serializers.DateTimeField(source="appointment.scheduled_at", read_only=True, default=None)

    class Meta:
        model = Visit
        fields = [
            "id",
            "visit_number",
            "visit_date",
            "visit_type",
            "token_number",
            "status",
            "check_in_at",
            "appointment_scheduled_at",
            "waiting_minutes",
            "patient",
            "patient_mrn",
            "patient_name",
            "department",
            "department_name",
            "assigned_doctor",
            "doctor_name",
            "encounter_id",
            "encounter_status",
        ]
        read_only_fields = fields

    def get_encounter_id(self, obj: Visit):
        enc = getattr(obj, "opd_encounter", None)
        return str(enc.id) if enc else None

    def get_encounter_status(self, obj: Visit):
        enc = getattr(obj, "opd_encounter", None)
        return enc.status if enc else None

    def get_waiting_minutes(self, obj: Visit) -> int:
        if not obj.check_in_at:
            return 0
        delta = timezone.now() - obj.check_in_at
        return max(0, int(delta.total_seconds() // 60))
