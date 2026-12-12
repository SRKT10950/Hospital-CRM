"""Serializers for Invoices, Line Items, and Adjustments."""
from decimal import Decimal

from rest_framework import serializers

from apps.invoices.models import Invoice, InvoiceAdjustment, InvoiceLine


class InvoiceLineInputSerializer(serializers.Serializer):
    service_catalog = serializers.UUIDField(required=False, allow_null=True)
    description_snapshot = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1.00"))
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)
    discount_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, default=Decimal("0.00"))
    tax_code = serializers.UUIDField(required=False, allow_null=True)


class InvoiceLineSerializer(serializers.ModelSerializer):
    service_code = serializers.CharField(source="service_catalog.code", read_only=True, default=None)
    tax_code_label = serializers.CharField(source="tax_code.code", read_only=True, default=None)

    class Meta:
        model = InvoiceLine
        fields = [
            "id",
            "line_type",
            "service_catalog",
            "service_code",
            "description_snapshot",
            "quantity",
            "unit_price",
            "discount_amount",
            "tax_code",
            "tax_code_label",
            "tax_rate_snapshot",
            "tax_amount",
            "line_total",
            "sort_order",
        ]


class InvoiceAdjustmentSerializer(serializers.ModelSerializer):
    issued_by_name = serializers.SerializerMethodField()

    class Meta:
        model = InvoiceAdjustment
        fields = [
            "id",
            "adjustment_type",
            "adjustment_number",
            "amount",
            "reason",
            "status",
            "issued_at",
            "issued_by",
            "issued_by_name",
        ]

    def get_issued_by_name(self, obj) -> str:
        if not obj.issued_by:
            return ""
        return obj.issued_by.get_full_name() or obj.issued_by.username


class InvoiceAdjustmentCreateSerializer(serializers.Serializer):
    adjustment_type = serializers.ChoiceField(choices=["credit_note", "debit_note"])
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    reason = serializers.CharField()


class InvoiceListSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.legal_name", read_only=True)
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    visit_number = serializers.CharField(source="visit.visit_number", read_only=True, default=None)
    net_total = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = Invoice
        fields = [
            "id",
            "invoice_number",
            "patient",
            "patient_name",
            "patient_mrn",
            "visit",
            "visit_number",
            "admission_id",
            "source_type",
            "status",
            "currency",
            "subtotal",
            "discount_total",
            "tax_total",
            "grand_total",
            "adjustment_total",
            "net_total",
            "posted_at",
            "created_at",
        ]


class InvoiceDetailSerializer(InvoiceListSerializer):
    hospital_name = serializers.CharField(source="hospital.display_name", read_only=True)
    hospital_legal_name = serializers.CharField(source="hospital.legal_name", read_only=True)
    hospital_address = serializers.CharField(source="hospital.address", read_only=True)
    hospital_phone = serializers.CharField(source="hospital.phone", read_only=True)
    hospital_tax_identifier = serializers.CharField(source="hospital.tax_identifier", read_only=True)
    patient_phone = serializers.CharField(source="patient.phone", read_only=True)
    posted_by_name = serializers.SerializerMethodField()
    voided_by_name = serializers.SerializerMethodField()
    lines = InvoiceLineSerializer(many=True, read_only=True)
    adjustments = InvoiceAdjustmentSerializer(many=True, read_only=True)

    class Meta(InvoiceListSerializer.Meta):
        fields = [
            *InvoiceListSerializer.Meta.fields,
            "hospital",
            "hospital_name",
            "hospital_legal_name",
            "hospital_address",
            "hospital_phone",
            "hospital_tax_identifier",
            "patient_phone",
            "invoice_discount_amount",
            "notes",
            "encounter",
            "appointment",
            "doctor",
            "policy_snapshot",
            "posted_by",
            "posted_by_name",
            "voided_at",
            "voided_by",
            "voided_by_name",
            "void_reason",
            "version",
            "lines",
            "adjustments",
        ]

    def get_posted_by_name(self, obj) -> str:
        if not obj.posted_by:
            return ""
        return obj.posted_by.get_full_name() or obj.posted_by.username

    def get_voided_by_name(self, obj) -> str:
        if not obj.voided_by:
            return ""
        return obj.voided_by.get_full_name() or obj.voided_by.username


class InvoiceCreateSerializer(serializers.Serializer):
    hospital = serializers.UUIDField(required=False, allow_null=True)
    patient = serializers.UUIDField()
    visit = serializers.UUIDField(required=False, allow_null=True)
    admission_id = serializers.UUIDField(required=False, allow_null=True)
    invoice_discount_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, default=Decimal("0.00")
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    lines = InvoiceLineInputSerializer(many=True, required=False, default=list)


class InvoiceUpdateSerializer(serializers.Serializer):
    visit = serializers.UUIDField(required=False, allow_null=True)
    admission_id = serializers.UUIDField(required=False, allow_null=True)
    invoice_discount_amount = serializers.DecimalField(max_digits=14, decimal_places=2, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)
    lines = InvoiceLineInputSerializer(many=True, required=False)


class InvoicePostSerializer(serializers.Serializer):
    idempotency_key = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")


class InvoiceVoidSerializer(serializers.Serializer):
    reason = serializers.CharField()
