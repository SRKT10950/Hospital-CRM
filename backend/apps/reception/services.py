"""Transactional services for Receptionist Portal."""
import uuid
from datetime import date

from django.db import transaction
from django.db.models import Count, Max, Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.core.audit import record_audit_event
from apps.core.exceptions import ConflictError
from apps.patients.models import Patient
from apps.patients.services import record_patient_visit
from apps.reception.models import Appointment, Visit
from apps.settings_catalog.models import Department, DoctorProfile


def _validate_active_refs(*, patient: Patient, department: Department, doctor: DoctorProfile | None):
    if not patient.is_active or patient.merged_into_id is not None:
        raise ConflictError("Inactive or merged patients cannot be scheduled or checked in.")
    if not department.is_active:
        raise ValidationError({"department": "Selected department is inactive."})
    if doctor is not None:
        if not doctor.is_active:
            raise ValidationError({"doctor": "Selected doctor is inactive."})
        if doctor.department_id != department.id:
            raise ValidationError({"doctor": "Selected doctor does not belong to the chosen department."})


@transaction.atomic
def create_appointment(*, validated_data: dict, actor, request=None) -> Appointment:
    patient = validated_data["patient"]
    department = validated_data["department"]
    doctor = validated_data.get("doctor")
    _validate_active_refs(patient=patient, department=department, doctor=doctor)

    appt = Appointment.objects.create(
        **validated_data,
        status="scheduled",
        created_by=actor,
        updated_by=actor,
    )
    record_audit_event(
        action="reception.appointment_created",
        resource_type="appointment",
        resource_id=str(appt.id),
        actor=actor,
        request=request,
        changed_fields={"patient_id": str(patient.id), "department_id": str(department.id)},
    )
    from apps.invoices.opd_auto import generate_invoice_for_appointment

    generate_invoice_for_appointment(
        appointment_id=appt.id,
        post_immediately=True,
        actor=actor,
        request=request,
    )
    return appt


@transaction.atomic
def cancel_appointment(*, appointment: Appointment, reason: str, actor, request=None) -> Appointment:
    locked = Appointment.objects.select_for_update().get(id=appointment.id)
    if locked.status != "scheduled":
        raise ConflictError(f"Cannot cancel appointment in status '{locked.status}'.")

    locked.status = "cancelled"
    locked.cancellation_reason = reason
    locked.cancelled_at = timezone.now()
    locked.updated_by = actor
    locked.version += 1
    locked.save(update_fields=["status", "cancellation_reason", "cancelled_at", "updated_by", "version", "updated_at"])

    record_audit_event(
        action="reception.appointment_cancelled",
        resource_type="appointment",
        resource_id=str(locked.id),
        actor=actor,
        request=request,
    )
    return locked


def _next_token_number(*, visit_date: date, department: Department) -> int:
    last = (
        Visit.objects.select_for_update()
        .filter(visit_date=visit_date, department=department)
        .aggregate(max_token=Max("token_number"))
        .get("max_token")
    )
    return (last or 0) + 1


def _generate_visit_number(visit_date: date) -> str:
    return f"VIS-{visit_date.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


@transaction.atomic
def check_in_visit(
    *,
    patient_id: uuid.UUID,
    department_id: uuid.UUID,
    assigned_doctor_id: uuid.UUID | None = None,
    visit_type: str = "opd",
    appointment: Appointment | None = None,
    actor,
    request=None,
) -> Visit:
    """Check in a patient (from appointment or walk-in), assign token, and prevent duplicate active check-in."""
    patient = Patient.objects.select_for_update().filter(id=patient_id).first()
    if patient is None:
        raise NotFound("Patient not found.")

    department = Department.objects.filter(id=department_id).first()
    if department is None:
        raise NotFound("Department not found.")

    doctor = None
    if assigned_doctor_id is not None:
        doctor = DoctorProfile.objects.filter(id=assigned_doctor_id).first()
        if doctor is None:
            raise NotFound("Doctor not found.")

    _validate_active_refs(patient=patient, department=department, doctor=doctor)

    today = timezone.localdate()

    if appointment is not None:
        locked_appt = Appointment.objects.select_for_update().get(id=appointment.id)
        if locked_appt.status != "scheduled":
            raise ConflictError(f"Appointment cannot be checked in from status '{locked_appt.status}'.")
        locked_appt.status = "checked_in"
        locked_appt.updated_by = actor
        locked_appt.version += 1
        locked_appt.save(update_fields=["status", "updated_by", "version", "updated_at"])
        appointment = locked_appt

    duplicate_active = Visit.objects.select_for_update().filter(
        patient=patient,
        visit_date=today,
        department=department,
        status__in=["checked_in", "in_consultation"],
    )
    if duplicate_active.exists():
        raise ConflictError("Patient already has an active check-in for this department today.")

    token_number = _next_token_number(visit_date=today, department=department)
    visit = Visit.objects.create(
        patient=patient,
        appointment=appointment,
        visit_number=_generate_visit_number(today),
        visit_date=today,
        visit_type=visit_type,
        status="checked_in",
        token_number=token_number,
        check_in_at=timezone.now(),
        department=department,
        assigned_doctor=doctor,
        created_by=actor,
        updated_by=actor,
    )

    record_patient_visit(patient=patient, visit_date=today, actor=actor)

    if appointment is not None:
        from apps.invoices.models import Invoice

        Invoice.objects.filter(appointment=appointment, visit__isnull=True).exclude(status="voided").update(
            visit=visit,
            updated_by=actor,
        )

    record_audit_event(
        action="reception.checked_in",
        resource_type="visit",
        resource_id=str(visit.id),
        actor=actor,
        request=request,
        changed_fields={
            "patient_id": str(patient.id),
            "department_id": str(department.id),
            "token_number": token_number,
        },
    )
    return visit


@transaction.atomic
def cancel_visit(*, visit: Visit, reason: str, actor, request=None) -> Visit:
    locked = Visit.objects.select_for_update().get(id=visit.id)
    if locked.status in ("completed", "cancelled"):
        raise ConflictError(f"Cannot cancel visit in status '{locked.status}'.")

    locked.status = "cancelled"
    locked.cancellation_reason = reason
    locked.cancelled_at = timezone.now()
    locked.updated_by = actor
    locked.version += 1
    locked.save(update_fields=["status", "cancellation_reason", "cancelled_at", "updated_by", "version", "updated_at"])

    record_audit_event(
        action="reception.visit_cancelled",
        resource_type="visit",
        resource_id=str(locked.id),
        actor=actor,
        request=request,
    )
    return locked


def get_queue_summary(*, queue_date: date, department_id: str | None = None) -> dict:
    """Return focused aggregate counts for the reception queue without fetching patient records."""
    qs = Visit.objects.filter(visit_date=queue_date)
    if department_id:
        qs = qs.filter(department_id=department_id)

    agg = qs.aggregate(
        total=Count("id"),
        checked_in=Count("id", filter=Q(status="checked_in")),
        in_consultation=Count("id", filter=Q(status="in_consultation")),
        completed=Count("id", filter=Q(status="completed")),
        cancelled=Count("id", filter=Q(status="cancelled")),
    )
    return {
        "date": queue_date.isoformat(),
        "department_id": department_id or None,
        "counts": agg,
    }
