"""Serializers for Billing, Payments, Allocations, Receipts, and Refunds."""
import uuid

from rest_framework import serializers

from apps.billing.models import Payment, PaymentAllocation, Receipt, Refund


class PaymentAllocationInputSerializer(serializers.Serializer):
    invoice = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)


class PaymentAllocationSerializer(serializers.ModelSerializer):
    invoice_number = serializers.CharField(source="invoice.invoice_number", read_only=True)

    class Meta:
        model = PaymentAllocation
        fields = [
            "id",
            "invoice",
            "invoice_number",
            "amount",
            "allocated_at",
        ]


class ReceiptSerializer(serializers.ModelSerializer):
    issued_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Receipt
        fields = [
            "id",
            "receipt_number",
            "issued_at",
            "issued_by",
            "issued_by_name",
        ]

    def get_issued_by_name(self, obj) -> str:
        if not obj.issued_by:
            return ""
        return obj.issued_by.get_full_name() or obj.issued_by.username


class RefundSerializer(serializers.ModelSerializer):
    invoice_number = serializers.CharField(source="invoice.invoice_number", read_only=True, default=None)
    requested_by_name = serializers.SerializerMethodField()
    approved_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Refund
        fields = [
            "id",
            "payment",
            "invoice",
            "invoice_number",
            "refund_number",
            "amount",
            "reason",
            "status",
            "requested_by",
            "requested_by_name",
            "requested_at",
            "approved_by",
            "approved_by_name",
            "approved_at",
            "processed_at",
            "rejection_reason",
        ]

    def get_requested_by_name(self, obj) -> str:
        if not obj.requested_by:
            return ""
        return obj.requested_by.get_full_name() or obj.requested_by.username

    def get_approved_by_name(self, obj) -> str:
        if not obj.approved_by:
            return ""
        return obj.approved_by.get_full_name() or obj.approved_by.username


class PaymentListSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.legal_name", read_only=True)
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    payment_method_name = serializers.CharField(source="payment_method.name", read_only=True)
    receipt_number = serializers.CharField(source="receipt.receipt_number", read_only=True, default=None)
    allocated_amount = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    unallocated_amount = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    refunded_amount = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id",
            "patient",
            "patient_name",
            "patient_mrn",
            "payment_method",
            "payment_method_name",
            "amount",
            "currency",
            "external_reference",
            "status",
            "received_at",
            "receipt_number",
            "allocated_amount",
            "unallocated_amount",
            "refunded_amount",
        ]


class PaymentDetailSerializer(PaymentListSerializer):
    hospital_name = serializers.CharField(source="hospital.display_name", read_only=True)
    hospital_address = serializers.CharField(source="hospital.address", read_only=True)
    hospital_phone = serializers.CharField(source="hospital.phone", read_only=True)
    hospital_email = serializers.CharField(source="hospital.email", read_only=True)
    patient_phone = serializers.CharField(source="patient.phone", read_only=True)
    patient_email = serializers.CharField(source="patient.email", read_only=True)
    patient_address = serializers.CharField(source="patient.address_line", read_only=True)
    received_by_name = serializers.SerializerMethodField()
    receipt = ReceiptSerializer(read_only=True)
    allocations = PaymentAllocationSerializer(many=True, read_only=True)
    refunds = RefundSerializer(many=True, read_only=True)

    class Meta(PaymentListSerializer.Meta):
        fields = [
            *PaymentListSerializer.Meta.fields,
            "hospital",
            "hospital_name",
            "hospital_address",
            "hospital_phone",
            "hospital_email",
            "patient_phone",
            "patient_email",
            "patient_address",
            "idempotency_key",
            "notes",
            "received_by",
            "received_by_name",
            "receipt",
            "allocations",
            "refunds",
        ]

    def get_received_by_name(self, obj) -> str:
        if not obj.received_by:
            return ""
        return obj.received_by.get_full_name() or obj.received_by.username


class PaymentCollectSerializer(serializers.Serializer):
    hospital = serializers.UUIDField(required=False, allow_null=True)
    patient = serializers.UUIDField()
    payment_method = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    external_reference = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    idempotency_key = serializers.CharField(max_length=128, required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    allocations = PaymentAllocationInputSerializer(many=True, required=False, default=list)

    def validate_idempotency_key(self, value: str) -> str:
        clean = (value or "").strip()
        return clean or f"pay-{uuid.uuid4().hex}"


class PaymentAllocateSerializer(serializers.Serializer):
    allocations = PaymentAllocationInputSerializer(many=True)


class PaymentCallbackSerializer(serializers.Serializer):
    hospital = serializers.UUIDField(required=False, allow_null=True)
    patient = serializers.UUIDField()
    payment_method = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    external_reference = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    idempotency_key = serializers.CharField(max_length=128)
    notes = serializers.CharField(required=False, allow_blank=True, default="Provider callback")
    allocations = PaymentAllocationInputSerializer(many=True, required=False, default=list)


class RefundRequestSerializer(serializers.Serializer):
    payment = serializers.UUIDField()
    invoice = serializers.UUIDField(required=False, allow_null=True)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    reason = serializers.CharField()


class RefundRejectSerializer(serializers.Serializer):
    reason = serializers.CharField()
