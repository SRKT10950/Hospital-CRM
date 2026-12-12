"""Transactional services for IPD Admissions, Bed Allocation, Transfers, and Daily Charges."""
import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.core.audit import record_audit_event
from apps.core.exceptions import ConflictError
from apps.ipd.models import BedAssignment, IPDAdmission, IPDDailyCharge, IPDTransfer
from apps.patients.models import Patient
from apps.reception.models import Visit
from apps.settings_catalog.models import Bed, DoctorProfile, HospitalProfile, ServiceCatalog, Ward

TWO_PLACES = Decimal("0.01")


def _q(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _resolve_hospital(hospital_id: uuid.UUID | None) -> HospitalProfile:
    if hospital_id is not None:
        hospital = HospitalProfile.objects.filter(id=hospital_id, is_active=True).first()
        if hospital is None:
            raise ValidationError({"hospital": "Hospital profile not found or inactive."})
        return hospital
    hospital = HospitalProfile.objects.filter(is_active=True).order_by("created_at").first()
    if hospital is None:
        raise ValidationError({"hospital": "No active hospital profile configured."})
    return hospital


def _generate_admission_number() -> str:
    return f"ADM-{timezone.localdate().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _lock_and_assign_bed(*, admission: IPDAdmission, bed_id: uuid.UUID, actor) -> Bed:
    bed = Bed.objects.select_for_update().select_related("ward").filter(id=bed_id).first()
    if bed is None or not bed.is_active:
        raise ValidationError({"bed": "Selected bed not found or inactive."})
    if bed.ward.hospital_id != admission.hospital_id:
        raise ValidationError({"bed": "Selected bed does not belong to this hospital."})
    if bed.status != "available":
        raise ConflictError(f"Bed {bed.ward.name} - {bed.bed_number} is currently '{bed.status}'.")
    if BedAssignment.objects.filter(bed=bed, end_at__isnull=True).exists():
        raise ConflictError(f"Bed {bed.ward.name} - {bed.bed_number} already has an active assignment.")

    BedAssignment.objects.create(
        admission=admission,
        bed=bed,
        start_at=timezone.now(),
        assigned_by=actor,
        created_by=actor,
        updated_by=actor,
    )
    bed.status = "occupied"
    bed.updated_by = actor
    bed.version += 1
    bed.save(update_fields=["status", "updated_by", "version", "updated_at"])
    return bed


@transaction.atomic
def create_admission(
    *,
    patient_id: uuid.UUID,
    hospital_id: uuid.UUID | None = None,
    admitting_doctor_id: uuid.UUID | None = None,
    source_visit_id: uuid.UUID | None = None,
    admission_source: str = "direct",
    bed_id: uuid.UUID | None = None,
    reason_for_admission: str = "",
    notes: str = "",
    actor,
    request=None,
) -> IPDAdmission:
    patient = Patient.objects.filter(id=patient_id).first()
    if patient is None:
        raise ValidationError({"patient": "Patient not found."})

    if IPDAdmission.objects.filter(patient=patient, status__in=("requested", "admitted", "discharge_ready")).exists():
        raise ConflictError("Patient already has an active IPD admission or pending request.")

    hospital = _resolve_hospital(hospital_id)

    doctor = None
    if admitting_doctor_id is not None:
        doctor = DoctorProfile.objects.filter(id=admitting_doctor_id, is_active=True).first()
        if doctor is None:
            raise ValidationError({"admitting_doctor": "Admitting doctor not found or inactive."})

    visit = None
    if source_visit_id is not None:
        visit = Visit.objects.filter(id=source_visit_id, patient=patient).first()
        if visit is None:
            raise ValidationError({"source_visit": "Source visit not found for this patient."})

    admission = IPDAdmission.objects.create(
        hospital=hospital,
        patient=patient,
        admission_number=_generate_admission_number(),
        admitting_doctor=doctor,
        source_visit=visit,
        admission_source=admission_source or "direct",
        status="requested",
        reason_for_admission=reason_for_admission or "",
        notes=notes or "",
        created_by=actor,
        updated_by=actor,
    )

    if bed_id is not None:
        bed = _lock_and_assign_bed(admission=admission, bed_id=bed_id, actor=actor)
        admission.current_bed = bed
        admission.status = "admitted"
        admission.admitted_at = timezone.now()
        admission.save(update_fields=["current_bed", "status", "admitted_at", "updated_at"])

    if visit is not None and admission.admission_source == "opd":
        from apps.opd.models import OPDEncounter

        encounter = OPDEncounter.objects.select_for_update().filter(visit=visit).first()
        if encounter is not None and encounter.status != "referred_to_ipd":
            encounter.status = "referred_to_ipd"
            encounter.updated_by = actor
            encounter.version += 1
            encounter.save(update_fields=["status", "updated_by", "version", "updated_at"])
            record_audit_event(
                action="opd.referred_to_ipd",
                resource_type="opd_encounter",
                resource_id=str(encounter.id),
                actor=actor,
                request=request,
                changed_fields={
                    "status": "referred_to_ipd",
                    "admission_id": str(admission.id),
                    "admission_number": admission.admission_number,
                },
            )

    record_audit_event(
        action="ipd.admission_created",
        resource_type="ipd_admission",
        resource_id=str(admission.id),
        actor=actor,
        request=request,
        changed_fields={
            "admission_number": admission.admission_number,
            "status": admission.status,
            "bed_id": str(bed_id) if bed_id else None,
        },
    )
    return admission


@transaction.atomic
def confirm_admission(
    *,
    admission_id: uuid.UUID,
    bed_id: uuid.UUID,
    actor,
    request=None,
) -> IPDAdmission:
    admission = IPDAdmission.objects.select_for_update().filter(id=admission_id).first()
    if admission is None:
        raise NotFound("IPD admission not found.")
    if admission.status != "requested":
        raise ConflictError(f"Cannot confirm admission in status '{admission.status}'.")

    bed = _lock_and_assign_bed(admission=admission, bed_id=bed_id, actor=actor)
    admission.current_bed = bed
    admission.status = "admitted"
    admission.admitted_at = timezone.now()
    admission.updated_by = actor
    admission.version += 1
    admission.save()

    record_audit_event(
        action="ipd.admission_confirmed",
        resource_type="ipd_admission",
        resource_id=str(admission.id),
        actor=actor,
        request=request,
        changed_fields={"bed_id": str(bed.id)},
    )
    return admission


@transaction.atomic
def transfer_bed(
    *,
    admission_id: uuid.UUID,
    to_bed_id: uuid.UUID,
    reason: str,
    actor,
    request=None,
) -> IPDAdmission:
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise ValidationError({"reason": "Transfer reason is required."})

    admission = IPDAdmission.objects.select_for_update().filter(id=admission_id).first()
    if admission is None:
        raise NotFound("IPD admission not found.")
    if admission.status not in ("admitted", "discharge_ready"):
        raise ConflictError(f"Cannot transfer bed for admission in status '{admission.status}'.")

    active_assignment = BedAssignment.objects.select_for_update().filter(admission=admission, end_at__isnull=True).first()
    if active_assignment is None:
        raise ConflictError("Admission has no active bed assignment to transfer from.")
    if str(active_assignment.bed_id) == str(to_bed_id):
        raise ValidationError({"to_bed": "Patient is already assigned to this bed."})

    bed_ids = sorted([str(active_assignment.bed_id), str(to_bed_id)])
    locked_beds = {str(b.id): b for b in Bed.objects.select_for_update().select_related("ward").filter(id__in=bed_ids)}

    from_bed = locked_beds.get(str(active_assignment.bed_id))
    to_bed = locked_beds.get(str(to_bed_id))
    if to_bed is None or not to_bed.is_active:
        raise ValidationError({"to_bed": "Target bed not found or inactive."})
    if to_bed.ward.hospital_id != admission.hospital_id:
        raise ValidationError({"to_bed": "Target bed does not belong to this hospital."})
    if to_bed.status != "available":
        raise ConflictError(f"Target bed {to_bed.ward.name} - {to_bed.bed_number} is currently '{to_bed.status}'.")
    if BedAssignment.objects.filter(bed=to_bed, end_at__isnull=True).exists():
        raise ConflictError("Target bed already has an active assignment.")

    now = timezone.now()
    active_assignment.end_at = now
    active_assignment.updated_by = actor
    active_assignment.version += 1
    active_assignment.save(update_fields=["end_at", "updated_by", "version", "updated_at"])

    from_bed.status = "available"
    from_bed.updated_by = actor
    from_bed.version += 1
    from_bed.save(update_fields=["status", "updated_by", "version", "updated_at"])

    BedAssignment.objects.create(
        admission=admission,
        bed=to_bed,
        start_at=now,
        assigned_by=actor,
        created_by=actor,
        updated_by=actor,
    )
    to_bed.status = "occupied"
    to_bed.updated_by = actor
    to_bed.version += 1
    to_bed.save(update_fields=["status", "updated_by", "version", "updated_at"])

    IPDTransfer.objects.create(
        admission=admission,
        from_bed=from_bed,
        to_bed=to_bed,
        transferred_at=now,
        reason=clean_reason,
        actor=actor,
        created_by=actor,
        updated_by=actor,
    )

    admission.current_bed = to_bed
    admission.updated_by = actor
    admission.version += 1
    admission.save(update_fields=["current_bed", "updated_by", "version", "updated_at"])

    record_audit_event(
        action="ipd.bed_transferred",
        resource_type="ipd_admission",
        resource_id=str(admission.id),
        actor=actor,
        request=request,
        changed_fields={"from_bed": str(from_bed.id), "to_bed": str(to_bed.id), "reason": clean_reason},
    )
    return admission


@transaction.atomic
def capture_daily_charge(
    *,
    admission_id: uuid.UUID,
    service_catalog_id: uuid.UUID,
    service_date: date | None = None,
    quantity: Decimal = Decimal("1.00"),
    notes: str = "",
    actor,
    request=None,
) -> IPDDailyCharge:
    admission = IPDAdmission.objects.select_for_update().filter(id=admission_id).first()
    if admission is None:
        raise NotFound("IPD admission not found.")
    if admission.status not in ("admitted", "discharge_ready"):
        raise ConflictError(f"Cannot capture charges for admission in status '{admission.status}'.")

    service = ServiceCatalog.objects.filter(id=service_catalog_id, is_active=True).first()
    if service is None:
        raise ValidationError({"service_catalog": "Service catalog item not found or inactive."})

    qty = Decimal(str(quantity))
    if qty <= Decimal("0"):
        raise ValidationError({"quantity": "Quantity must be greater than zero."})

    unit_price = _q(service.base_fee)
    line_total = _q(qty * unit_price)

    charge = IPDDailyCharge.objects.create(
        admission=admission,
        service_catalog=service,
        service_date=service_date or timezone.localdate(),
        quantity=qty,
        unit_price_snapshot=unit_price,
        line_total=line_total,
        status="captured",
        notes=notes or "",
        captured_by=actor,
        created_by=actor,
        updated_by=actor,
    )

    record_audit_event(
        action="ipd.daily_charge_captured",
        resource_type="ipd_admission",
        resource_id=str(admission.id),
        actor=actor,
        request=request,
        changed_fields={
            "charge_id": str(charge.id),
            "service": service.code,
            "line_total": str(line_total),
        },
    )
    return charge


@transaction.atomic
def mark_discharge_ready(*, admission_id: uuid.UUID, actor, request=None) -> IPDAdmission:
    admission = IPDAdmission.objects.select_for_update().filter(id=admission_id).first()
    if admission is None:
        raise NotFound("IPD admission not found.")
    if admission.status != "admitted":
        raise ConflictError(f"Cannot mark admission discharge-ready from status '{admission.status}'.")

    admission.status = "discharge_ready"
    admission.discharge_ready_at = timezone.now()
    admission.updated_by = actor
    admission.version += 1
    admission.save(update_fields=["status", "discharge_ready_at", "updated_by", "version", "updated_at"])

    record_audit_event(
        action="ipd.discharge_ready",
        resource_type="ipd_admission",
        resource_id=str(admission.id),
        actor=actor,
        request=request,
    )
    return admission


@transaction.atomic
def cancel_admission(*, admission_id: uuid.UUID, reason: str, actor, request=None) -> IPDAdmission:
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise ValidationError({"reason": "Cancellation reason is required."})

    admission = IPDAdmission.objects.select_for_update().filter(id=admission_id).first()
    if admission is None:
        raise NotFound("IPD admission not found.")
    if admission.status != "requested":
        raise ConflictError("Only requested admissions (before bed occupancy) can be cancelled.")

    admission.status = "cancelled"
    admission.notes = f"{admission.notes}\nCancelled: {clean_reason}".strip()
    admission.updated_by = actor
    admission.version += 1
    admission.save(update_fields=["status", "notes", "updated_by", "version", "updated_at"])

    record_audit_event(
        action="ipd.admission_cancelled",
        resource_type="ipd_admission",
        resource_id=str(admission.id),
        actor=actor,
        request=request,
        changed_fields={"reason": clean_reason},
    )
    return admission


def get_ward_bed_availability() -> list[dict]:
    wards = Ward.objects.filter(is_active=True).prefetch_related("beds").order_by("name")
    result = []
    for ward in wards:
        beds = []
        available_count = 0
        occupied_count = 0
        for bed in ward.beds.filter(is_active=True).order_by("bed_number"):
            if bed.status == "available":
                available_count += 1
            elif bed.status == "occupied":
                occupied_count += 1
            beds.append(
                {
                    "id": str(bed.id),
                    "bed_number": bed.bed_number,
                    "status": bed.status,
                }
            )
        result.append(
            {
                "id": str(ward.id),
                "name": ward.name,
                "ward_type": ward.ward_type,
                "available_count": available_count,
                "occupied_count": occupied_count,
                "total_count": len(beds),
                "beds": beds,
            }
        )
    return result
