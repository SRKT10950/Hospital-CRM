"""Serializers for IPD Admissions, Bed Assignments, Transfers, and Daily Charges."""
from decimal import Decimal

from rest_framework import serializers

from apps.ipd.models import (
    BedAssignment,
    IPDAdmission,
    IPDDailyCharge,
    IPDTransfer,
    IPDVitalSign,
    IPDVitalSignAmendment,
)


class BedAssignmentSerializer(serializers.ModelSerializer):
    bed_label = serializers.SerializerMethodField()

    class Meta:
        model = BedAssignment
        fields = ["id", "bed", "bed_label", "start_at", "end_at"]

    def get_bed_label(self, obj) -> str:
        return f"{obj.bed.ward.name} - {obj.bed.bed_number}"


class IPDTransferSerializer(serializers.ModelSerializer):
    from_bed_label = serializers.SerializerMethodField()
    to_bed_label = serializers.SerializerMethodField()
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = IPDTransfer
        fields = [
            "id",
            "from_bed",
            "from_bed_label",
            "to_bed",
            "to_bed_label",
            "transferred_at",
            "reason",
            "actor_name",
        ]

    def get_from_bed_label(self, obj) -> str:
        return f"{obj.from_bed.ward.name} - {obj.from_bed.bed_number}"

    def get_to_bed_label(self, obj) -> str:
        return f"{obj.to_bed.ward.name} - {obj.to_bed.bed_number}"

    def get_actor_name(self, obj) -> str:
        return obj.actor.get_full_name() or obj.actor.username if obj.actor else ""


class IPDDailyChargeSerializer(serializers.ModelSerializer):
    service_code = serializers.CharField(source="service_catalog.code", read_only=True)
    service_name = serializers.CharField(source="service_catalog.name", read_only=True)

    class Meta:
        model = IPDDailyCharge
        fields = [
            "id",
            "service_catalog",
            "service_code",
            "service_name",
            "service_date",
            "quantity",
            "unit_price_snapshot",
            "line_total",
            "status",
            "notes",
        ]


class IPDAdmissionListSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.legal_name", read_only=True)
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    patient_age = serializers.IntegerField(source="patient.age", read_only=True, allow_null=True)
    patient_gender = serializers.CharField(source="patient.gender", read_only=True, allow_null=True)
    patient_blood_group = serializers.CharField(source="patient.blood_group", read_only=True, allow_blank=True)
    patient_phone = serializers.CharField(source="patient.phone", read_only=True, allow_blank=True)
    doctor_name = serializers.CharField(source="admitting_doctor.full_name", read_only=True, default=None)
    ward_name = serializers.CharField(source="current_bed.ward.name", read_only=True, default=None)
    bed_number = serializers.CharField(source="current_bed.bed_number", read_only=True, default=None)

    class Meta:
        model = IPDAdmission
        fields = [
            "id",
            "admission_number",
            "patient",
            "patient_name",
            "patient_mrn",
            "patient_age",
            "patient_gender",
            "patient_blood_group",
            "patient_phone",
            "admitting_doctor",
            "doctor_name",
            "admission_source",
            "status",
            "current_bed",
            "ward_name",
            "bed_number",
            "admitted_at",
            "discharge_ready_at",
            "discharged_at",
            "created_at",
        ]


class IPDAdmissionDetailSerializer(IPDAdmissionListSerializer):
    bed_assignments = BedAssignmentSerializer(many=True, read_only=True)
    transfers = IPDTransferSerializer(many=True, read_only=True)
    daily_charges = IPDDailyChargeSerializer(many=True, read_only=True)

    class Meta(IPDAdmissionListSerializer.Meta):
        fields = [
            *IPDAdmissionListSerializer.Meta.fields,
            "hospital",
            "source_visit",
            "reason_for_admission",
            "notes",
            "version",
            "bed_assignments",
            "transfers",
            "daily_charges",
        ]


class IPDAdmissionCreateSerializer(serializers.Serializer):
    hospital = serializers.UUIDField(required=False, allow_null=True)
    patient = serializers.UUIDField()
    admitting_doctor = serializers.UUIDField(required=False, allow_null=True)
    source_visit = serializers.UUIDField(required=False, allow_null=True)
    admission_source = serializers.ChoiceField(choices=["direct", "opd", "emergency"], default="direct")
    bed = serializers.UUIDField(required=False, allow_null=True)
    reason_for_admission = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class IPDConfirmSerializer(serializers.Serializer):
    bed = serializers.UUIDField()


class IPDTransferCreateSerializer(serializers.Serializer):
    to_bed = serializers.UUIDField()
    reason = serializers.CharField()


class IPDCaptureChargeSerializer(serializers.Serializer):
    service_catalog = serializers.UUIDField()
    service_date = serializers.DateField(required=False, allow_null=True)
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1.00"))
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class IPDCancelSerializer(serializers.Serializer):
    reason = serializers.CharField()


class IPDVitalSignAmendmentSerializer(serializers.ModelSerializer):
    amended_by_name = serializers.SerializerMethodField()

    class Meta:
        model = IPDVitalSignAmendment
        fields = [
            "id",
            "version_number",
            "previous_value_numeric",
            "previous_systolic",
            "previous_diastolic",
            "previous_unit",
            "previous_note",
            "reason",
            "amended_by_name",
            "amended_at",
        ]

    def get_amended_by_name(self, obj) -> str:
        return obj.amended_by.get_full_name() or obj.amended_by.username if obj.amended_by else ""


class IPDVitalSignSerializer(serializers.ModelSerializer):
    recorded_by_name = serializers.SerializerMethodField()
    data_type = serializers.CharField(source="vital_definition.data_type", read_only=True)
    amendments = IPDVitalSignAmendmentSerializer(many=True, read_only=True)

    class Meta:
        model = IPDVitalSign
        fields = [
            "id",
            "patient",
            "admission",
            "vital_definition",
            "vital_code_snapshot",
            "vital_label_snapshot",
            "data_type",
            "value_numeric",
            "systolic_value",
            "diastolic_value",
            "unit_snapshot",
            "ucum_code_snapshot",
            "effective_at",
            "recorded_by_name",
            "note",
            "version",
            "amendments",
        ]

    def get_recorded_by_name(self, obj) -> str:
        return obj.recorded_by.get_full_name() or obj.recorded_by.username if obj.recorded_by else ""


class IPDVitalSignCreateSerializer(serializers.Serializer):
    vital_definition = serializers.UUIDField()
    value_numeric = serializers.DecimalField(max_digits=10, decimal_places=3, required=False, allow_null=True)
    systolic_value = serializers.DecimalField(max_digits=8, decimal_places=2, required=False, allow_null=True)
    diastolic_value = serializers.DecimalField(max_digits=8, decimal_places=2, required=False, allow_null=True)
    unit = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    effective_at = serializers.DateTimeField(required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, default="")


class IPDVitalSignAmendSerializer(serializers.Serializer):
    value_numeric = serializers.DecimalField(max_digits=10, decimal_places=3, required=False, allow_null=True)
    systolic_value = serializers.DecimalField(max_digits=8, decimal_places=2, required=False, allow_null=True)
    diastolic_value = serializers.DecimalField(max_digits=8, decimal_places=2, required=False, allow_null=True)
    unit = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    note = serializers.CharField(required=False, allow_blank=True, default=None, allow_null=True)
    reason = serializers.CharField()
