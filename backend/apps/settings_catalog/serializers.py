"""Serializers for System Settings."""
import re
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
    VitalSignDefinition,
    Ward,
)

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


class HospitalProfileSerializer(serializers.ModelSerializer):
    logo_url = serializers.SerializerMethodField()
    favicon_url = serializers.SerializerMethodField()
    login_background_url = serializers.SerializerMethodField()

    class Meta:
        model = HospitalProfile
        fields = [
            "id",
            "code",
            "legal_name",
            "display_name",
            "short_name",
            "browser_title",
            "registration_number",
            "tax_identifier",
            "gstin",
            "phone",
            "email",
            "address",
            "timezone",
            "currency",
            "primary_color",
            "secondary_color",
            "accent_color",
            "pdf_header_text",
            "pdf_footer_text",
            "logo_url",
            "favicon_url",
            "login_background_url",
            "patient_inactivity_years",
            "is_active",
            "version",
            "updated_at",
        ]
        read_only_fields = ["id", "logo_url", "favicon_url", "login_background_url", "version", "updated_at"]

    def get_logo_url(self, obj) -> str:
        return "/api/v1/settings/branding/assets/logo/" if obj.logo_storage_key else ""

    def get_favicon_url(self, obj) -> str:
        return "/api/v1/settings/branding/assets/favicon/" if obj.favicon_storage_key else ""

    def get_login_background_url(self, obj) -> str:
        return "/api/v1/settings/branding/assets/login_background/" if obj.login_bg_storage_key else ""

    def _validate_hex(self, value: str, field_label: str) -> str:
        clean = (value or "").strip()
        if clean and not HEX_COLOR_RE.match(clean):
            raise serializers.ValidationError(f"{field_label} must be a 6-digit hex color like #1f6688.")
        return clean

    def validate_primary_color(self, value: str) -> str:
        return self._validate_hex(value, "Primary color")

    def validate_secondary_color(self, value: str) -> str:
        return self._validate_hex(value, "Secondary color")

    def validate_accent_color(self, value: str) -> str:
        return self._validate_hex(value, "Accent color")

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
            "revisit_duration",
            "revisit_unit",
            "revisit_effective_date",
            "revisit_policy_version",
            "is_active",
            "version",
            "updated_at",
        ]
        read_only_fields = ["id", "department_name", "revisit_policy_version", "version", "updated_at"]

    def validate_consultation_fee(self, value: Decimal) -> Decimal:
        if value < Decimal("0.00"):
            raise serializers.ValidationError("Consultation fee cannot be negative.")
        return value

    def update(self, instance, validated_data):
        revisit_changed = any(
            k in validated_data and getattr(instance, k) != validated_data[k]
            for k in ("revisit_duration", "revisit_unit", "revisit_effective_date", "consultation_fee")
        )
        updated = super().update(instance, validated_data)
        if revisit_changed:
            updated.revisit_policy_version += 1
            updated.save(update_fields=["revisit_policy_version", "updated_at"])
        return updated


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


class VitalSignDefinitionSerializer(serializers.ModelSerializer):
    class Meta:
        model = VitalSignDefinition
        fields = [
            "id",
            "code",
            "label",
            "data_type",
            "default_unit",
            "allowed_units",
            "ucum_code",
            "precision",
            "min_value",
            "max_value",
            "loinc_code",
            "is_active",
            "version",
            "updated_at",
        ]
        read_only_fields = ["id", "version", "updated_at"]

    def validate(self, attrs):
        min_v = attrs.get("min_value")
        max_v = attrs.get("max_value")
        if min_v is not None and max_v is not None and min_v > max_v:
            raise serializers.ValidationError({"min_value": "Minimum value cannot exceed maximum value."})
        return attrs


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
