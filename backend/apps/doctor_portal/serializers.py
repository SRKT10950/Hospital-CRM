"""Serializers for Doctor Portal."""
from rest_framework import serializers

from apps.doctor_portal.models import DoctorDelegation
from apps.opd.models import OPDEncounter


class DoctorFollowUpSerializer(serializers.ModelSerializer):
    visit_number = serializers.CharField(source="visit.visit_number", read_only=True)
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    patient_name = serializers.CharField(source="patient.legal_name", read_only=True)
    doctor_name = serializers.CharField(source="doctor.full_name", read_only=True, default="")

    class Meta:
        model = OPDEncounter
        fields = [
            "id",
            "visit",
            "visit_number",
            "patient",
            "patient_mrn",
            "patient_name",
            "doctor",
            "doctor_name",
            "diagnosis_summary",
            "follow_up_at",
            "follow_up_plan",
            "finalized_at",
        ]
        read_only_fields = fields


class DoctorDelegationSerializer(serializers.ModelSerializer):
    delegating_doctor_name = serializers.CharField(source="delegating_doctor.full_name", read_only=True)
    delegate_doctor_name = serializers.CharField(source="delegate_doctor.full_name", read_only=True)

    class Meta:
        model = DoctorDelegation
        fields = [
            "id",
            "delegating_doctor",
            "delegating_doctor_name",
            "delegate_doctor",
            "delegate_doctor_name",
            "starts_at",
            "ends_at",
            "reason",
            "is_active",
        ]
        read_only_fields = ["id", "delegating_doctor_name", "delegate_doctor_name"]

    def validate(self, attrs):
        if attrs["delegating_doctor"] == attrs["delegate_doctor"]:
            raise serializers.ValidationError("Cannot delegate to yourself.")
        if attrs["ends_at"] <= attrs["starts_at"]:
            raise serializers.ValidationError("ends_at must be after starts_at.")
        return attrs
