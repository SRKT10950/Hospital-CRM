"""Serializers for System Settings."""
from decimal import Decimal

from rest_framework import serializers

from apps.core.models import AuditEvent
from apps.settings_catalog.models import (
    Bed,
    ConfigurableStatus,
    Department,
    DoctorProfile,
    HospitalProfile,
    InvoiceSequence,
    PaymentMethod,
    ServiceCatalog,
    TaxCode,
    Ward,
)


class HospitalProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = HospitalProfile
        fields = [
            "id",
            "code",
            "legal_name",
            "display_name",
            "registration_number",
            "tax_identifier",
            "phone",
            "email",
            "address",
            "currency",
            "patient_inactivity_years",
            "is_active",
            "version",
            "updated_at",
        ]
        read_only_fields = ["id", "version", "updated_at"]

    def validate_patient_inactivity_years(self, value: int) -> int:
        if value < 1 or value > 50:
            raise serializers.ValidationError("Patient inactivity years must be between 1 and 50.")
        return value


class DepartmentSerializer(serializers.ModelSerializer):
    hospital_name = serializers.CharField(source="hospital.display_name", read_only=True)

    class Meta:
        model = Department
        fields = ["id", "hospital", "hospital_name", "code", "name", "is_active", "version", "updated_at"]
        read_only_fields = ["id", "hospital_name", "version", "updated_at"]


class DoctorProfileSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)

    class Meta:
        model = DoctorProfile
        fields = [
            "id",
            "user",
            "department",
            "department_name",
            "staff_code",
            "full_name",
            "specialization",
            "consultation_fee",
            "is_active",
            "version",
            "updated_at",
        ]
        read_only_fields = ["id", "department_name", "version", "updated_at"]

    def validate_consultation_fee(self, value: Decimal) -> Decimal:
        if value < Decimal("0.00"):
            raise serializers.ValidationError("Consultation fee cannot be negative.")
        return value


class TaxCodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaxCode
        fields = ["id", "code", "name", "rate_percent", "is_active", "version", "updated_at"]
        read_only_fields = ["id", "version", "updated_at"]

    def validate_rate_percent(self, value: Decimal) -> Decimal:
        if value < Decimal("0.00") or value > Decimal("100.00"):
            raise serializers.ValidationError("Tax rate must be between 0 and 100.")
        return value


class ServiceCatalogSerializer(serializers.ModelSerializer):
    tax_code_label = serializers.CharField(source="tax_code.code", read_only=True, default="")

    class Meta:
        model = ServiceCatalog
        fields = [
            "id",
            "code",
            "name",
            "category",
            "base_fee",
            "tax_code",
            "tax_code_label",
            "is_active",
            "version",
            "updated_at",
        ]
        read_only_fields = ["id", "tax_code_label", "version", "updated_at"]

    def validate_base_fee(self, value: Decimal) -> Decimal:
        if value < Decimal("0.00"):
            raise serializers.ValidationError("Base fee cannot be negative.")
        return value


class WardSerializer(serializers.ModelSerializer):
    hospital_name = serializers.CharField(source="hospital.display_name", read_only=True)

    class Meta:
        model = Ward
        fields = ["id", "hospital", "hospital_name", "name", "ward_type", "is_active", "version", "updated_at"]
        read_only_fields = ["id", "hospital_name", "version", "updated_at"]


class BedSerializer(serializers.ModelSerializer):
    ward_name = serializers.CharField(source="ward.name", read_only=True)

    class Meta:
        model = Bed
        fields = ["id", "ward", "ward_name", "bed_number", "status", "is_active", "version", "updated_at"]
        read_only_fields = ["id", "ward_name", "version", "updated_at"]


class PaymentMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentMethod
        fields = ["id", "code", "name", "requires_reference", "is_active", "version", "updated_at"]
        read_only_fields = ["id", "version", "updated_at"]


class InvoiceSequenceSerializer(serializers.ModelSerializer):
    hospital_name = serializers.CharField(source="hospital.display_name", read_only=True)

    class Meta:
        model = InvoiceSequence
        fields = [
            "id",
            "hospital",
            "hospital_name",
            "financial_year",
            "prefix",
            "next_number",
            "is_active",
            "version",
            "updated_at",
        ]
        read_only_fields = ["id", "hospital_name", "version", "updated_at"]

    def validate_next_number(self, value: int) -> int:
        if value < 1:
            raise serializers.ValidationError("Next number must be at least 1.")
        return value


class ConfigurableStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConfigurableStatus
        fields = [
            "id",
            "domain",
            "code",
            "label",
            "sort_order",
            "is_terminal",
            "is_active",
            "version",
            "updated_at",
        ]
        read_only_fields = ["id", "version", "updated_at"]


class SettingsAuditSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source="actor.username", read_only=True, default="system")

    class Meta:
        model = AuditEvent
        fields = [
            "id",
            "actor_username",
            "action",
            "resource_type",
            "resource_id",
            "timestamp",
            "changed_fields",
        ]
        read_only_fields = fields
