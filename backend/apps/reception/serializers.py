"""Serializers for Receptionist Portal."""
from decimal import Decimal

from django.db.models import Sum
from rest_framework import serializers

from apps.reception.models import Appointment, Visit


class AppointmentSerializer(serializers.ModelSerializer):
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    patient_name = serializers.CharField(source="patient.legal_name", read_only=True)
    patient_blood_group = serializers.CharField(source="patient.blood_group", read_only=True, default="")
    department_name = serializers.CharField(source="department.name", read_only=True)
    doctor_name = serializers.CharField(source="doctor.full_name", read_only=True, default="")
    visit_id = serializers.SerializerMethodField()
    visit_number = serializers.SerializerMethodField()
    visit_status = serializers.SerializerMethodField()
    token_number = serializers.SerializerMethodField()
    encounter_id = serializers.SerializerMethodField()
    invoice_id = serializers.SerializerMethodField()
    invoice_number = serializers.SerializerMethodField()
    invoice_status = serializers.SerializerMethodField()
    invoice_grand_total = serializers.SerializerMethodField()
    invoice_balance_due = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = [
            "id",
            "patient",
            "patient_mrn",
            "patient_name",
            "patient_blood_group",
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
            "visit_id",
            "visit_number",
            "visit_status",
            "token_number",
            "encounter_id",
            "invoice_id",
            "invoice_number",
            "invoice_status",
            "invoice_grand_total",
            "invoice_balance_due",
        ]
        read_only_fields = [
            "id",
            "status",
            "cancellation_reason",
            "cancelled_at",
            "created_at",
            "visit_id",
            "visit_number",
            "visit_status",
            "token_number",
            "encounter_id",
            "invoice_id",
            "invoice_number",
            "invoice_status",
            "invoice_grand_total",
            "invoice_balance_due",
        ]

    def _get_visit(self, obj: Appointment):
        try:
            return obj.visit
        except Visit.DoesNotExist:
            return None

    def _get_primary_invoice(self, obj: Appointment):
        cache_attr = "_cached_primary_invoice"
        if hasattr(obj, cache_attr):
            return getattr(obj, cache_attr)
        invoices = [inv for inv in obj.invoices.all() if inv.status != "voided"]
        invoices.sort(key=lambda i: i.created_at, reverse=True)
        primary = invoices[0] if invoices else None
        setattr(obj, cache_attr, primary)
        return primary

    def get_visit_id(self, obj: Appointment):
        v = self._get_visit(obj)
        return str(v.id) if v else None

    def get_visit_number(self, obj: Appointment):
        v = self._get_visit(obj)
        return v.visit_number if v else ""

    def get_visit_status(self, obj: Appointment):
        v = self._get_visit(obj)
        return v.status if v else ""

    def get_token_number(self, obj: Appointment):
        v = self._get_visit(obj)
        return v.token_number if v else None

    def get_encounter_id(self, obj: Appointment):
        v = self._get_visit(obj)
        if not v:
            return None
        enc = getattr(v, "opd_encounter", None)
        return str(enc.id) if enc else None

    def get_invoice_id(self, obj: Appointment):
        inv = self._get_primary_invoice(obj)
        return str(inv.id) if inv else None

    def get_invoice_number(self, obj: Appointment):
        inv = self._get_primary_invoice(obj)
        return (inv.invoice_number or f"DRAFT-{str(inv.id)[:8]}") if inv else ""

    def get_invoice_status(self, obj: Appointment):
        inv = self._get_primary_invoice(obj)
        return inv.status if inv else ""

    def get_invoice_grand_total(self, obj: Appointment):
        inv = self._get_primary_invoice(obj)
        return f"{inv.net_total:.2f}" if inv else "0.00"

    def get_invoice_balance_due(self, obj: Appointment):
        inv = self._get_primary_invoice(obj)
        if not inv:
            return "0.00"
        paid = inv.payment_allocations.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        balance = max(Decimal("0.00"), inv.net_total - paid).quantize(Decimal("0.01"))
        return f"{balance:.2f}"


class RecordAppointmentVitalsSerializer(serializers.Serializer):
    bp_systolic = serializers.DecimalField(max_digits=8, decimal_places=2, required=False, allow_null=True)
    bp_diastolic = serializers.DecimalField(max_digits=8, decimal_places=2, required=False, allow_null=True)
    heart_rate = serializers.DecimalField(max_digits=8, decimal_places=2, required=False, allow_null=True)
    temperature_c = serializers.DecimalField(max_digits=8, decimal_places=2, required=False, allow_null=True)
    spo2 = serializers.DecimalField(max_digits=8, decimal_places=2, required=False, allow_null=True)
    respiratory_rate = serializers.DecimalField(max_digits=8, decimal_places=2, required=False, allow_null=True)
    weight_kg = serializers.DecimalField(max_digits=8, decimal_places=2, required=False, allow_null=True)
    height_cm = serializers.DecimalField(max_digits=8, decimal_places=2, required=False, allow_null=True)

    def validate(self, attrs):
        if not any(v is not None for v in attrs.values()):
            raise serializers.ValidationError("Provide at least one vital sign value.")
        return attrs


class ApplyAppointmentDiscountSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    note = serializers.CharField(max_length=500, allow_blank=False, trim_whitespace=True)


class MarkAppointmentPaymentSerializer(serializers.Serializer):
    discount_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, default=Decimal("0.00"), min_value=Decimal("0.00")
    )
    discount_note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="", trim_whitespace=True)
    payment_method = serializers.UUIDField(required=False, allow_null=True)
    amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, default=Decimal("0.00"), min_value=Decimal("0.00")
    )
    external_reference = serializers.CharField(max_length=128, required=False, allow_blank=True, default="", trim_whitespace=True)
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default="", trim_whitespace=True)
    idempotency_key = serializers.CharField(max_length=128, required=False, allow_blank=True, default="", trim_whitespace=True)

    def validate(self, attrs):
        disc = attrs.get("discount_amount") or Decimal("0.00")
        amt = attrs.get("amount") or Decimal("0.00")
        if disc <= Decimal("0.00") and amt <= Decimal("0.00"):
            raise serializers.ValidationError("Provide a payment amount or a discount amount greater than zero.")
        if disc > Decimal("0.00") and not (attrs.get("discount_note") or "").strip():
            raise serializers.ValidationError({"discount_note": "Discount reason / note is required when applying a discount."})
        if amt > Decimal("0.00") and not attrs.get("payment_method"):
            raise serializers.ValidationError({"payment_method": "Payment method is required when recording a payment."})
        return attrs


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
