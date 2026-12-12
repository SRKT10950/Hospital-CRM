"""API views for Receptionist Portal."""
from datetime import date

from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.services import collect_payment
from apps.core.audit import record_audit_event
from apps.core.exceptions import ConflictError
from apps.core.permissions import HasCRMPermission
from apps.invoices.models import Invoice
from apps.invoices.services import _recalculate_invoice_totals, create_invoice_adjustment
from apps.opd.models import ClinicalObservation, OPDEncounter
from apps.opd.services import start_encounter_from_visit
from apps.reception.models import Appointment, Visit
from apps.reception.serializers import (
    ApplyAppointmentDiscountSerializer,
    AppointmentCheckInSerializer,
    AppointmentSerializer,
    CancelWithReasonSerializer,
    MarkAppointmentPaymentSerializer,
    RecordAppointmentVitalsSerializer,
    VisitQueueSerializer,
    WalkInCheckInSerializer,
)
from apps.reception.services import (
    cancel_appointment,
    cancel_visit,
    check_in_visit,
    create_appointment,
    get_queue_summary,
)

VITAL_UNITS = {
    "bp_systolic": "mmHg",
    "bp_diastolic": "mmHg",
    "heart_rate": "bpm",
    "temperature_c": "C",
    "spo2": "%",
    "respiratory_rate": "breaths/min",
    "weight_kg": "kg",
    "height_cm": "cm",
}


def _parse_date_param(raw: str | None) -> date:
    if not raw:
        return timezone.localdate()
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValidationError({"date": "Invalid ISO date format (YYYY-MM-DD)."}) from exc


class AppointmentViewSet(viewsets.ModelViewSet):
    """Appointment scheduling, check-in, and cancellation."""

    permission_classes = [HasCRMPermission]
    permission_map = {
        "list": "reception.view",
        "retrieve": "reception.view",
        "create": "reception.manage",
        "check_in": "reception.manage",
        "cancel": "reception.manage",
        "record_vitals": "reception.manage",
        "apply_discount": "reception.manage",
        "mark_payment": "reception.manage",
    }
    serializer_class = AppointmentSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = (
            Appointment.objects.select_related(
                "patient",
                "department",
                "doctor",
                "visit",
                "visit__opd_encounter",
            )
            .prefetch_related("invoices", "invoices__payment_allocations")
            .all()
        )
        params = self.request.query_params
        if params.get("date"):
            target_date = _parse_date_param(params.get("date"))
            qs = qs.filter(scheduled_at__date=target_date)
        if params.get("department_id"):
            qs = qs.filter(department_id=params["department_id"])

        explicit_status = (params.get("status") or "").strip()
        view_all = (params.get("view_all") or "").strip().lower() in ("true", "1", "yes")
        if explicit_status:
            qs = qs.filter(status=explicit_status)
        elif not view_all and self.action == "list":
            qs = qs.filter(status__in=("scheduled", "checked_in")).exclude(
                Q(visit__status__in=("completed", "cancelled"))
            )
        return qs.order_by("scheduled_at")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appt = create_appointment(
            validated_data=serializer.validated_data,
            actor=request.user,
            request=request,
        )
        refreshed = self.get_queryset().filter(id=appt.id).first() or appt
        return Response(AppointmentSerializer(refreshed).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="check-in")
    def check_in(self, request, pk=None):
        appt = self.get_object()
        serializer = AppointmentCheckInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        doctor_id = serializer.validated_data.get("assigned_doctor") or appt.doctor_id
        visit = check_in_visit(
            patient_id=appt.patient_id,
            department_id=appt.department_id,
            assigned_doctor_id=doctor_id,
            visit_type=serializer.validated_data["visit_type"],
            appointment=appt,
            actor=request.user,
            request=request,
        )
        return Response(VisitQueueSerializer(visit).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="record-vitals")
    @transaction.atomic
    def record_vitals(self, request, pk=None):
        appt = self.get_object()
        serializer = RecordAppointmentVitalsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        visit = Visit.objects.filter(appointment=appt).first()
        if visit is None:
            visit = check_in_visit(
                patient_id=appt.patient_id,
                department_id=appt.department_id,
                assigned_doctor_id=appt.doctor_id,
                visit_type="opd",
                appointment=appt,
                actor=request.user,
                request=request,
            )

        encounter = OPDEncounter.objects.filter(visit=visit).first()
        if encounter is None:
            encounter = start_encounter_from_visit(
                visit_id=visit.id,
                doctor_id=visit.assigned_doctor_id,
                actor=request.user,
                request=request,
            )

        now = timezone.now()
        recorded = []
        for code, val in serializer.validated_data.items():
            if val is None:
                continue
            obs = ClinicalObservation.objects.create(
                encounter=encounter,
                code=code,
                value=val,
                unit=VITAL_UNITS[code],
                observed_at=now,
                recorded_by=request.user,
                created_by=request.user,
                updated_by=request.user,
            )
            recorded.append(obs.code)

        record_audit_event(
            action="reception.vitals_recorded",
            resource_type="appointment",
            resource_id=str(appt.id),
            actor=request.user,
            request=request,
            changed_fields={"encounter_id": str(encounter.id), "codes": recorded},
        )

        refreshed = self.get_queryset().filter(id=appt.id).first() or appt
        data = AppointmentSerializer(refreshed).data
        data["recorded_codes"] = recorded
        return Response(data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="apply-discount")
    @transaction.atomic
    def apply_discount(self, request, pk=None):
        appt = self.get_object()
        serializer = ApplyAppointmentDiscountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        amount = serializer.validated_data["amount"]
        note = serializer.validated_data["note"]

        invoice = (
            Invoice.objects.select_for_update()
            .filter(appointment=appt)
            .exclude(status="voided")
            .order_by("-created_at")
            .first()
        )
        if invoice is None:
            raise ConflictError("No active invoice found for this appointment.")

        paid = invoice.payment_allocations.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        balance_due = max(Decimal("0.00"), invoice.net_total - paid).quantize(Decimal("0.01"))
        if amount > balance_due:
            raise ValidationError(
                {"amount": f"Discount ({amount:.2f}) cannot exceed remaining balance due ({balance_due:.2f})."}
            )

        if invoice.status == "draft":
            invoice.invoice_discount_amount = (invoice.invoice_discount_amount or Decimal("0.00")) + amount
            existing_notes = (invoice.notes or "").strip()
            discount_note = f"Discount ({amount:.2f}): {note}"
            invoice.notes = f"{existing_notes}\n{discount_note}".strip() if existing_notes else discount_note
            _recalculate_invoice_totals(invoice)
            invoice.updated_by = request.user
            invoice.version += 1
            invoice.save()
        elif invoice.status == "posted":
            create_invoice_adjustment(
                invoice_id=invoice.id,
                adjustment_type="credit_note",
                amount=amount,
                reason=f"Discount: {note}",
                actor=request.user,
                request=request,
            )
        else:
            raise ConflictError(f"Cannot apply discount to invoice in status '{invoice.status}'.")

        record_audit_event(
            action="reception.discount_applied",
            resource_type="appointment",
            resource_id=str(appt.id),
            actor=request.user,
            request=request,
            changed_fields={
                "invoice_id": str(invoice.id),
                "amount": f"{amount:.2f}",
                "note": note,
            },
        )

        refreshed = self.get_queryset().filter(id=appt.id).first() or appt
        return Response(AppointmentSerializer(refreshed).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="mark-payment")
    @transaction.atomic
    def mark_payment(self, request, pk=None):
        """Atomically apply an optional discount and collect payment so any failure rolls back both."""
        appt = self.get_object()
        serializer = MarkAppointmentPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        discount_amount = data.get("discount_amount") or Decimal("0.00")
        discount_note = (data.get("discount_note") or "").strip()
        payment_amount = data.get("amount") or Decimal("0.00")
        payment_method_id = data.get("payment_method")
        external_reference = (data.get("external_reference") or "").strip()
        notes = (data.get("notes") or "").strip()
        idempotency_key = (data.get("idempotency_key") or "").strip() or f"rec-pay-{appt.id}-{discount_amount}-{payment_amount}"

        invoice = (
            Invoice.objects.select_for_update()
            .filter(appointment=appt)
            .exclude(status="voided")
            .order_by("-created_at")
            .first()
        )
        if invoice is None:
            raise ConflictError("No active invoice found for this appointment.")

        paid = invoice.payment_allocations.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        balance_due = max(Decimal("0.00"), invoice.net_total - paid).quantize(Decimal("0.01"))

        if discount_amount > balance_due:
            raise ValidationError(
                {"discount_amount": f"Discount ({discount_amount:.2f}) cannot exceed balance due ({balance_due:.2f})."}
            )

        remaining_after_discount = (balance_due - discount_amount).quantize(Decimal("0.01"))
        if payment_amount > remaining_after_discount:
            raise ValidationError(
                {
                    "amount": (
                        f"Payment amount ({payment_amount:.2f}) cannot exceed remaining payable "
                        f"balance ({remaining_after_discount:.2f})."
                    )
                }
            )

        if discount_amount > Decimal("0.00"):
            if invoice.status == "draft":
                invoice.invoice_discount_amount = (invoice.invoice_discount_amount or Decimal("0.00")) + discount_amount
                existing_notes = (invoice.notes or "").strip()
                disc_line = f"Discount ({discount_amount:.2f}): {discount_note}"
                invoice.notes = f"{existing_notes}\n{disc_line}".strip() if existing_notes else disc_line
                _recalculate_invoice_totals(invoice)
                invoice.updated_by = request.user
                invoice.version += 1
                invoice.save()
            elif invoice.status == "posted":
                create_invoice_adjustment(
                    invoice_id=invoice.id,
                    adjustment_type="credit_note",
                    amount=discount_amount,
                    reason=f"Discount: {discount_note}",
                    actor=request.user,
                    request=request,
                )
            else:
                raise ConflictError(f"Cannot apply discount to invoice in status '{invoice.status}'.")

            record_audit_event(
                action="reception.discount_applied",
                resource_type="appointment",
                resource_id=str(appt.id),
                actor=request.user,
                request=request,
                changed_fields={
                    "invoice_id": str(invoice.id),
                    "amount": f"{discount_amount:.2f}",
                    "note": discount_note,
                },
            )

        if payment_amount > Decimal("0.00"):
            collect_payment(
                patient_id=appt.patient_id,
                payment_method_id=payment_method_id,
                amount=payment_amount,
                idempotency_key=idempotency_key,
                hospital_id=invoice.hospital_id,
                external_reference=external_reference,
                notes=notes or f"Payment at Reception for {invoice.invoice_number or invoice.id}",
                allocations=[{"invoice": invoice.id, "amount": payment_amount}],
                actor=request.user,
                request=request,
            )

        refreshed = self.get_queryset().filter(id=appt.id).first() or appt
        return Response(AppointmentSerializer(refreshed).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        appt = self.get_object()
        serializer = CancelWithReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = cancel_appointment(
            appointment=appt,
            reason=serializer.validated_data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(AppointmentSerializer(updated).data, status=status.HTTP_200_OK)


class WalkInCheckInView(APIView):
    """Walk-in patient check-in endpoint."""

    permission_classes = [HasCRMPermission]
    required_permission = "reception.manage"

    def post(self, request):
        serializer = WalkInCheckInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        visit = check_in_visit(
            patient_id=serializer.validated_data["patient"],
            department_id=serializer.validated_data["department"],
            assigned_doctor_id=serializer.validated_data.get("assigned_doctor"),
            visit_type=serializer.validated_data["visit_type"],
            actor=request.user,
            request=request,
        )
        return Response(VisitQueueSerializer(visit).data, status=status.HTTP_201_CREATED)


class CancelVisitView(APIView):
    """Cancel an active visit with a documented reason."""

    permission_classes = [HasCRMPermission]
    required_permission = "reception.manage"

    def post(self, request, pk):
        visit = generics.get_object_or_404(Visit, pk=pk)
        serializer = CancelWithReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = cancel_visit(
            visit=visit,
            reason=serializer.validated_data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(VisitQueueSerializer(updated).data, status=status.HTTP_200_OK)


class ReceptionQueueView(generics.ListAPIView):
    """Paginated reception work queue filtered by date, department, and status."""

    permission_classes = [HasCRMPermission]
    required_permission = "reception.view"
    serializer_class = VisitQueueSerializer

    def get_queryset(self):
        params = self.request.query_params
        queue_date = _parse_date_param(params.get("date"))
        qs = Visit.objects.select_related("patient", "department", "assigned_doctor").filter(visit_date=queue_date)
        if params.get("department_id"):
            qs = qs.filter(department_id=params["department_id"])
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        return qs.order_by("token_number")


class ReceptionQueueSummaryView(APIView):
    """Focused aggregate summary for the reception queue."""

    permission_classes = [HasCRMPermission]
    required_permission = "reception.view"

    def get(self, request):
        queue_date = _parse_date_param(request.query_params.get("date"))
        department_id = request.query_params.get("department_id") or None
        return Response(
            get_queue_summary(queue_date=queue_date, department_id=department_id),
            status=status.HTTP_200_OK,
        )
