"""Serializers for Discharge and DischargeAmendments."""
from rest_framework import serializers

from apps.discharge.models import Discharge, DischargeAmendment
from apps.discharge.services import _get_ipd_financial_summary


class DischargeAmendmentSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = DischargeAmendment
        fields = [
            "id",
            "version_number",
            "summary",
            "instructions",
            "follow_up_plan",
            "reason",
            "author_name",
            "authored_at",
        ]

    def get_author_name(self, obj) -> str:
        return obj.author.get_full_name() or obj.author.username if obj.author else ""


class DischargeListSerializer(serializers.ModelSerializer):
    admission_number = serializers.CharField(source="admission.admission_number", read_only=True)
    patient_id = serializers.UUIDField(source="admission.patient_id", read_only=True)
    patient_name = serializers.CharField(source="admission.patient.legal_name", read_only=True)
    patient_mrn = serializers.CharField(source="admission.patient.mrn", read_only=True)
    admission_status = serializers.CharField(source="admission.status", read_only=True)

    class Meta:
        model = Discharge
        fields = [
            "id",
            "admission",
            "admission_number",
            "patient_id",
            "patient_name",
            "patient_mrn",
            "admission_status",
            "status",
            "planned_at",
            "discharged_at",
            "clinical_cleared",
            "financial_cleared",
            "pharmacy_cleared",
            "require_financial_clearance",
            "created_at",
        ]


class DischargeDetailSerializer(DischargeListSerializer):
    authorized_by_name = serializers.SerializerMethodField()
    financial_summary = serializers.SerializerMethodField()
    amendments = DischargeAmendmentSerializer(many=True, read_only=True)

    class Meta(DischargeListSerializer.Meta):
        fields = [
            *DischargeListSerializer.Meta.fields,
            "summary",
            "instructions",
            "follow_up_plan",
            "authorized_by",
            "authorized_by_name",
            "authorized_at",
            "version",
            "financial_summary",
            "amendments",
        ]

    def get_authorized_by_name(self, obj) -> str:
        if not obj.authorized_by:
            return ""
        return obj.authorized_by.get_full_name() or obj.authorized_by.username

    def get_financial_summary(self, obj) -> dict:
        return _get_ipd_financial_summary(obj.admission)


class DischargeCreateSerializer(serializers.Serializer):
    admission = serializers.UUIDField()
    planned_at = serializers.DateTimeField(required=False, allow_null=True)
    summary = serializers.CharField(required=False, allow_blank=True, default="")
    instructions = serializers.CharField(required=False, allow_blank=True, default="")
    follow_up_plan = serializers.CharField(required=False, allow_blank=True, default="")
    require_financial_clearance = serializers.BooleanField(required=False, allow_null=True, default=None)


class DischargeUpdateSerializer(serializers.Serializer):
    planned_at = serializers.DateTimeField(required=False, allow_null=True)
    summary = serializers.CharField(required=False, allow_blank=True)
    instructions = serializers.CharField(required=False, allow_blank=True)
    follow_up_plan = serializers.CharField(required=False, allow_blank=True)
    clinical_cleared = serializers.BooleanField(required=False)
    financial_cleared = serializers.BooleanField(required=False)
    pharmacy_cleared = serializers.BooleanField(required=False)
    require_financial_clearance = serializers.BooleanField(required=False)


class DischargeAmendSerializer(serializers.Serializer):
    summary = serializers.CharField()
    instructions = serializers.CharField()
    follow_up_plan = serializers.CharField(required=False, allow_blank=True, default="")
    reason = serializers.CharField()
