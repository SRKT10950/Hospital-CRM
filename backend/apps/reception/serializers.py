"""Serializers for Receptionist Portal."""
from rest_framework import serializers

from apps.reception.models import Appointment, Visit


class AppointmentSerializer(serializers.ModelSerializer):
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    patient_name = serializers.CharField(source="patient.legal_name", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    doctor_name = serializers.CharField(source="doctor.full_name", read_only=True, default="")

    class Meta:
        model = Appointment
        fields = [
            "id",
            "patient",
            "patient_mrn",
            "patient_name",
            "department",
            "department_name",
            "doctor",
            "doctor_name",
            "scheduled_at",
            "status",
            "source",
            "notes",
            "cancellation_reason",
            "cancelled_at",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "cancellation_reason",
            "cancelled_at",
            "created_at",
        ]


class WalkInCheckInSerializer(serializers.Serializer):
    patient = serializers.UUIDField()
    department = serializers.UUIDField()
    assigned_doctor = serializers.UUIDField(required=False, allow_null=True)
    visit_type = serializers.ChoiceField(choices=Visit.VISIT_TYPE_CHOICES, default="opd")


class AppointmentCheckInSerializer(serializers.Serializer):
    assigned_doctor = serializers.UUIDField(required=False, allow_null=True)
    visit_type = serializers.ChoiceField(choices=Visit.VISIT_TYPE_CHOICES, default="opd")


class CancelWithReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500, allow_blank=False, trim_whitespace=True)


class VisitQueueSerializer(serializers.ModelSerializer):
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    patient_name = serializers.CharField(source="patient.legal_name", read_only=True)
    patient_phone = serializers.CharField(source="patient.phone", read_only=True)
    patient_age = serializers.IntegerField(source="patient.age", read_only=True)
    patient_gender = serializers.CharField(source="patient.gender", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    doctor_name = serializers.CharField(source="assigned_doctor.full_name", read_only=True, default="")

    class Meta:
        model = Visit
        fields = [
            "id",
            "visit_number",
            "visit_date",
            "visit_type",
            "status",
            "token_number",
            "check_in_at",
            "patient",
            "patient_mrn",
            "patient_name",
            "patient_phone",
            "patient_age",
            "patient_gender",
            "department",
            "department_name",
            "assigned_doctor",
            "doctor_name",
            "appointment",
            "cancellation_reason",
            "cancelled_at",
        ]
        read_only_fields = fields
