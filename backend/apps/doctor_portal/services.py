"""Authorization, summary, and query services for Doctor Portal."""
import uuid
from datetime import date

from django.db.models import Count, Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.core.audit import record_audit_event
from apps.doctor_portal.models import DoctorDelegation
from apps.opd.models import OPDEncounter
from apps.opd.serializers import OPDEncounterDetailSerializer
from apps.patients.models import Patient
from apps.reception.models import Appointment, Visit


def get_authorized_doctor_ids(user) -> list[uuid.UUID] | None:
    """Return None for unrestricted users, or list of own + actively delegated DoctorProfile IDs."""
    if user.is_superuser or user.has_crm_permission("doctor.view_all"):
        return None

    doc_profile = getattr(user, "doctor_profile", None)
    if doc_profile is None or not doc_profile.is_active:
        return []

    now = timezone.now()
    delegated_ids = list(
        DoctorDelegation.objects.filter(
            delegate_doctor=doc_profile,
            is_active=True,
            starts_at__lte=now,
            ends_at__gte=now,
        ).values_list("delegating_doctor_id", flat=True)
    )
    return [doc_profile.id, *delegated_ids]


def get_assigned_queue_queryset(*, user, queue_date: date, status_filter: str | None = None):
    doctor_ids = get_authorized_doctor_ids(user)
    qs = (
        Visit.objects.select_related("patient", "department", "assigned_doctor", "opd_encounter")
        .filter(visit_date=queue_date)
        .exclude(status="cancelled")
        .exclude(opd_encounter__status="referred_to_ipd")
    )
    if doctor_ids is not None:
        if not doctor_ids:
            return qs.none()
        qs = qs.filter(Q(assigned_doctor_id__in=doctor_ids) | Q(opd_encounter__doctor_id__in=doctor_ids))
    if status_filter:
        qs = qs.filter(status=status_filter)
    return qs.order_by("token_number")


def get_assigned_appointments_queryset(*, user, target_date: date):
    doctor_ids = get_authorized_doctor_ids(user)
    qs = Appointment.objects.select_related("patient", "department", "doctor").filter(scheduled_at__date=target_date)
    if doctor_ids is not None:
        if not doctor_ids:
            return qs.none()
        qs = qs.filter(doctor_id__in=doctor_ids)
    return qs.order_by("scheduled_at")


def get_follow_up_tasks_queryset(*, user):
    doctor_ids = get_authorized_doctor_ids(user)
    qs = OPDEncounter.objects.select_related("visit", "patient", "doctor").filter(
        status="finalized",
        follow_up_at__isnull=False,
    )
    if doctor_ids is not None:
        if not doctor_ids:
            return qs.none()
        qs = qs.filter(doctor_id__in=doctor_ids)
    return qs.order_by("follow_up_at")


def get_doctor_dashboard_summary(*, user, target_date: date) -> dict:
    """Efficient aggregate dashboard counts without fetching patient records."""
    queue_qs = get_assigned_queue_queryset(user=user, queue_date=target_date)
    queue_counts = queue_qs.aggregate(
        waiting=Count("id", filter=Q(status="checked_in")),
        in_consultation=Count("id", filter=Q(status="in_consultation")),
        completed_today=Count("id", filter=Q(status="completed")),
    )
    appt_count = get_assigned_appointments_queryset(user=user, target_date=target_date).filter(
        status="scheduled"
    ).count()
    follow_up_count = get_follow_up_tasks_queryset(user=user).count()

    return {
        "date": target_date.isoformat(),
        "counts": {
            **queue_counts,
            "scheduled_appointments": appt_count,
            "follow_ups_due": follow_up_count,
        },
    }


def get_authorized_patient_summary(*, user, patient_id: uuid.UUID, request=None) -> dict:
    """Return patient summary + recent encounters only if doctor is assigned/delegated to this patient."""
    patient = Patient.objects.filter(id=patient_id).first()
    if patient is None:
        raise NotFound("Patient not found.")

    doctor_ids = get_authorized_doctor_ids(user)
    if doctor_ids is not None:
        if not doctor_ids:
            raise PermissionDenied("You are not authorized to access this patient's summary.")
        has_visit = Visit.objects.filter(patient=patient, assigned_doctor_id__in=doctor_ids).exists()
        has_appt = Appointment.objects.filter(patient=patient, doctor_id__in=doctor_ids).exists()
        has_enc = OPDEncounter.objects.filter(patient=patient, doctor_id__in=doctor_ids).exists()
        if not (has_visit or has_appt or has_enc):
            raise PermissionDenied("Patient is not assigned to you or an active delegation.")

    encounters = (
        OPDEncounter.objects.select_related("visit", "visit__department", "patient", "doctor")
        .prefetch_related("observations__recorded_by", "note_versions__author")
        .filter(patient=patient)
        .order_by("-created_at")[:10]
    )

    record_audit_event(
        action="doctor_portal.patient_viewed",
        resource_type="patient",
        resource_id=str(patient.id),
        actor=user,
        request=request,
    )

    return {
        "patient": {
            "id": str(patient.id),
            "mrn": patient.mrn,
            "legal_name": patient.legal_name,
            "preferred_name": patient.preferred_name,
            "date_of_birth": patient.date_of_birth.isoformat() if patient.date_of_birth else None,
            "age": patient.age,
            "gender": patient.gender,
            "phone": patient.phone,
            "is_active": patient.is_active,
        },
        "recent_encounters": OPDEncounterDetailSerializer(encounters, many=True).data,
    }
