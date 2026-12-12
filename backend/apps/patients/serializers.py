"""Serializers for Patient Master."""
import re

from django.utils import timezone
from rest_framework import serializers

from apps.patients.models import Patient, PatientContact, PatientIdentifier, PatientMergeEvent
from apps.patients.services import get_inactivity_threshold_years, is_patient_stale

_PHONE_ALLOWED_RE = re.compile(r"^[0-9+\-()\s]{7,32}$")


def validate_phone_format(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        return ""
    if not _PHONE_ALLOWED_RE.match(cleaned):
        raise serializers.ValidationError("Enter a valid phone number (7-32 characters: digits, +, -, spaces).")
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) < 7:
        raise serializers.ValidationError("Phone number must contain at least 7 digits.")
    return cleaned


class PatientIdentifierSerializer(serializers.ModelSerializer):
    class Meta:
        model = PatientIdentifier
        fields = ["id", "identifier_type", "identifier_value", "issuer", "is_active"]
        read_only_fields = ["id"]


class PatientContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = PatientContact
        fields = ["id", "contact_type", "name", "relationship", "phone", "is_emergency"]
        read_only_fields = ["id"]

    def validate_phone(self, value: str) -> str:
        cleaned = validate_phone_format(value)
        if not cleaned:
            raise serializers.ValidationError("Contact phone number is required.")
        return cleaned


def calculate_age_from_dob(dob) -> int:
    today = timezone.localdate()
    years = today.year - dob.year
    if (today.month, today.day) < (dob.month, dob.day):
        years -= 1
    return max(0, years)


class PatientListSerializer(serializers.ModelSerializer):
    has_portal_password = serializers.BooleanField(read_only=True)

    class Meta:
        model = Patient
        validators = []
        fields = [
            "id",
            "hospital_id",
            "mrn",
            "legal_name",
            "preferred_name",
            "date_of_birth",
            "age",
            "gender",
            "blood_group",
            "phone",
            "email",
            "last_visit_date",
            "has_portal_password",
            "is_active",
        ]
        read_only_fields = fields


class PatientDetailSerializer(serializers.ModelSerializer):
    identifiers = PatientIdentifierSerializer(many=True, read_only=True)
    contacts = PatientContactSerializer(many=True, read_only=True)
    has_portal_password = serializers.BooleanField(read_only=True)
    inactivity_threshold_years = serializers.SerializerMethodField()
    is_stale_for_inactivity = serializers.SerializerMethodField()

    class Meta:
        model = Patient
        validators = []
        fields = [
            "id",
            "hospital_id",
            "mrn",
            "legal_name",
            "preferred_name",
            "date_of_birth",
            "age",
            "gender",
            "blood_group",
            "sex_at_birth",
            "phone",
            "email",
            "address_line",
            "city",
            "state",
            "postal_code",
            "country",
            "last_visit_date",
            "has_portal_password",
            "inactivity_threshold_years",
            "is_stale_for_inactivity",
            "is_active",
            "merged_into",
            "identifiers",
            "contacts",
            "version",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_inactivity_threshold_years(self, obj: Patient) -> int:
        return get_inactivity_threshold_years()

    def get_is_stale_for_inactivity(self, obj: Patient) -> bool:
        return is_patient_stale(obj)


class PatientWriteSerializer(serializers.ModelSerializer):
    mrn = serializers.CharField(max_length=64, required=False, allow_blank=True)
    age = serializers.IntegerField(min_value=0, max_value=150, required=False, allow_null=True)
    password = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=128)
    identifiers = PatientIdentifierSerializer(many=True, required=False)
    contacts = PatientContactSerializer(many=True, required=False)

    class Meta:
        model = Patient
        validators = []
        fields = [
            "hospital_id",
            "mrn",
            "legal_name",
            "preferred_name",
            "date_of_birth",
            "age",
            "gender",
            "blood_group",
            "sex_at_birth",
            "phone",
            "email",
            "address_line",
            "city",
            "state",
            "postal_code",
            "country",
            "password",
            "is_active",
            "identifiers",
            "contacts",
        ]

    def validate(self, attrs):
        dob_in_attrs = "date_of_birth" in attrs
        dob = attrs.get("date_of_birth") if dob_in_attrs else (self.instance.date_of_birth if self.instance else None)

        if dob is not None:
            attrs["age"] = calculate_age_from_dob(dob)
        else:
            age_in_attrs = "age" in attrs
            age = attrs.get("age") if age_in_attrs else (self.instance.age if self.instance else None)
            if age is None:
                raise serializers.ValidationError({"age": "Age is required when date of birth is empty."})
        return attrs

    def validate_password(self, value: str) -> str:
        if value and len(value) < 8:
            raise serializers.ValidationError("Portal password must be at least 8 characters.")
        return value

    def validate_legal_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Legal name is required.")
        return cleaned

    def validate_date_of_birth(self, value):
        if value is not None and value > timezone.localdate():
            raise serializers.ValidationError("Date of birth cannot be in the future.")
        return value

    def validate_phone(self, value: str) -> str:
        return validate_phone_format(value)


class PatientMergeRequestSerializer(serializers.Serializer):
    source_patient_id = serializers.UUIDField()
    target_patient_id = serializers.UUIDField()
    reason = serializers.CharField(max_length=1000, allow_blank=False, trim_whitespace=True)

    def validate(self, attrs):
        if attrs["source_patient_id"] == attrs["target_patient_id"]:
            raise serializers.ValidationError("Source and target patients must be different.")
        return attrs


class PatientMergeEventSerializer(serializers.ModelSerializer):
    approved_by_username = serializers.CharField(source="approved_by.username", read_only=True)

    class Meta:
        model = PatientMergeEvent
        fields = [
            "id",
            "source_patient",
            "target_patient",
            "reason",
            "approved_by",
            "approved_by_username",
            "merged_at",
        ]
        read_only_fields = fields
