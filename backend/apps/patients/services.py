"""Business logic and transactional services for Patient Master."""
import uuid
from datetime import date

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.core.audit import record_audit_event
from apps.core.exceptions import ConflictError
from apps.patients.models import (
    DEFAULT_HOSPITAL_ID,
    Patient,
    PatientContact,
    PatientIdentifier,
    PatientMergeEvent,
)


def get_inactivity_threshold_years() -> int:
    """Return configured years without a visit before a patient is considered inactive."""
    try:
        from apps.settings_catalog.models import HospitalProfile

        configured = (
            HospitalProfile.objects.filter(is_active=True)
            .order_by("created_at")
            .values_list("patient_inactivity_years", flat=True)
            .first()
        )
        if configured is not None:
            return max(1, int(configured))
    except Exception:
        pass
    return max(1, int(getattr(settings, "PATIENT_INACTIVITY_YEARS", 2)))


def get_inactivity_cutoff_date(years: int | None = None) -> date:
    """Compute the cutoff date (today minus threshold years, safe for Feb 29)."""
    threshold = years if years is not None else get_inactivity_threshold_years()
    today = timezone.localdate()
    try:
        return today.replace(year=today.year - threshold)
    except ValueError:
        return today.replace(year=today.year - threshold, day=28)


def is_patient_stale(patient: Patient, years: int | None = None) -> bool:
    """Return True if patient's last_visit_date is on or before the inactivity cutoff."""
    if patient.last_visit_date is None:
        return False
    return patient.last_visit_date <= get_inactivity_cutoff_date(years)


@transaction.atomic
def record_patient_visit(*, patient: Patient, visit_date: date | None = None, actor=None) -> Patient:
    """Auto-update patient.last_visit_date from OPD/IPD workflows."""
    effective_date = visit_date or timezone.localdate()
    if patient.last_visit_date is None or effective_date > patient.last_visit_date:
        patient.last_visit_date = effective_date
        if actor is not None:
            patient.updated_by = actor
        patient.save(update_fields=["last_visit_date", "updated_by", "updated_at"])
    return patient


@transaction.atomic
def deactivate_stale_patients(*, threshold_years: int | None = None, actor=None, request=None) -> int:
    """Deactivate active patients whose last_visit_date exceeds the configured inactivity threshold."""
    cutoff = get_inactivity_cutoff_date(threshold_years)
    stale_qs = Patient.objects.select_for_update().filter(
        is_active=True,
        merged_into__isnull=True,
        last_visit_date__isnull=False,
        last_visit_date__lte=cutoff,
    )
    stale_ids = list(stale_qs.values_list("id", flat=True))
    if not stale_ids:
        return 0

    updated_count = Patient.objects.filter(id__in=stale_ids).update(is_active=False)
    record_audit_event(
        action="patient.auto_deactivated_inactivity",
        resource_type="patient",
        resource_id="batch",
        actor=actor,
        request=request,
        changed_fields={
            "count": updated_count,
            "cutoff_date": cutoff.isoformat(),
        },
    )
    return updated_count


def _generate_mrn() -> str:
    return f"MRN-{uuid.uuid4().hex[:10].upper()}"


@transaction.atomic
def create_patient(*, validated_data: dict, actor, request=None) -> Patient:
    """Register a new patient with optional identifiers and contacts."""
    identifiers_data = validated_data.pop("identifiers", [])
    contacts_data = validated_data.pop("contacts", [])
    raw_password = validated_data.pop("password", "")
    hospital_id = validated_data.get("hospital_id") or DEFAULT_HOSPITAL_ID
    mrn = (validated_data.get("mrn") or "").strip() or _generate_mrn()

    if Patient.objects.filter(hospital_id=hospital_id, mrn=mrn).exists():
        raise ConflictError(f"A patient with MRN '{mrn}' already exists in this hospital.")

    validated_data["hospital_id"] = hospital_id
    validated_data["mrn"] = mrn
    validated_data["created_by"] = actor
    validated_data["updated_by"] = actor

    try:
        patient = Patient(**validated_data)
        if raw_password:
            patient.set_portal_password(raw_password)
        patient.save()
        for ident in identifiers_data:
            PatientIdentifier.objects.create(
                patient=patient,
                created_by=actor,
                updated_by=actor,
                **ident,
            )
        for contact in contacts_data:
            PatientContact.objects.create(
                patient=patient,
                created_by=actor,
                updated_by=actor,
                **contact,
            )
    except IntegrityError as exc:
        raise ConflictError("Patient or identifier conflicts with an existing record.") from exc

    record_audit_event(
        action="patient.created",
        resource_type="patient",
        resource_id=str(patient.id),
        actor=actor,
        request=request,
        changed_fields={"mrn": patient.mrn},
    )
    return patient


@transaction.atomic
def update_patient(*, patient: Patient, validated_data: dict, actor, request=None) -> Patient:
    """Update patient master data; rejects merged patients and MRN collisions."""
    if patient.merged_into_id is not None:
        raise ConflictError("Merged patient records cannot be modified.")

    identifiers_data = validated_data.pop("identifiers", None)
    contacts_data = validated_data.pop("contacts", None)
    raw_password = validated_data.pop("password", "")

    new_mrn = validated_data.pop("mrn", None)
    if new_mrn is not None and new_mrn.strip() and new_mrn.strip() != patient.mrn:
        raise ValidationError({"mrn": "MRN is non-editable once assigned."})

    changed_keys = list(validated_data.keys())
    for attr, value in validated_data.items():
        setattr(patient, attr, value)
    if raw_password:
        patient.set_portal_password(raw_password)
        changed_keys.append("portal_password")
    patient.updated_by = actor
    patient.version = patient.version + 1

    try:
        patient.save()
        if identifiers_data is not None:
            patient.identifiers.all().delete()
            for ident in identifiers_data:
                PatientIdentifier.objects.create(
                    patient=patient,
                    created_by=actor,
                    updated_by=actor,
                    **ident,
                )
            changed_keys.append("identifiers")
        if contacts_data is not None:
            patient.contacts.all().delete()
            for contact in contacts_data:
                PatientContact.objects.create(
                    patient=patient,
                    created_by=actor,
                    updated_by=actor,
                    **contact,
                )
            changed_keys.append("contacts")
    except IntegrityError as exc:
        raise ConflictError("Patient update conflicts with an existing record.") from exc

    record_audit_event(
        action="patient.updated",
        resource_type="patient",
        resource_id=str(patient.id),
        actor=actor,
        request=request,
        changed_fields={"fields": changed_keys},
    )
    return patient


@transaction.atomic
def deactivate_patient(*, patient: Patient, actor, request=None) -> Patient:
    """Soft-deactivate a patient record."""
    if not patient.is_active:
        raise ConflictError("Patient is already inactive.")
    patient.is_active = False
    patient.updated_by = actor
    patient.version = patient.version + 1
    patient.save(update_fields=["is_active", "updated_by", "version", "updated_at"])

    record_audit_event(
        action="patient.deactivated",
        resource_type="patient",
        resource_id=str(patient.id),
        actor=actor,
        request=request,
    )
    return patient


def find_duplicate_candidates(
    *,
    hospital_id: uuid.UUID = DEFAULT_HOSPITAL_ID,
    legal_name: str = "",
    phone: str = "",
    date_of_birth=None,
    exclude_id: uuid.UUID | None = None,
) -> list[dict]:
    """Find potential duplicate patients for manual review (never auto-merges)."""
    cleaned_name = (legal_name or "").strip()
    cleaned_phone = (phone or "").strip()

    filters = Q()
    if cleaned_phone:
        filters |= Q(phone=cleaned_phone)
    if cleaned_name and date_of_birth:
        filters |= Q(legal_name__iexact=cleaned_name, date_of_birth=date_of_birth)
    elif cleaned_name and len(cleaned_name) >= 3:
        filters |= Q(legal_name__iexact=cleaned_name)

    if not filters:
        return []

    qs = Patient.objects.filter(hospital_id=hospital_id, is_active=True, merged_into__isnull=True).filter(filters)
    if exclude_id is not None:
        qs = qs.exclude(id=exclude_id)

    results = []
    for candidate in qs[:25]:
        reasons = []
        if cleaned_phone and candidate.phone == cleaned_phone:
            reasons.append("phone")
        if cleaned_name and candidate.legal_name.lower() == cleaned_name.lower():
            reasons.append("legal_name")
        if date_of_birth and candidate.date_of_birth == date_of_birth:
            reasons.append("date_of_birth")
        results.append({"patient": candidate, "match_reasons": reasons})
    return results


@transaction.atomic
def merge_patients(
    *,
    source_patient_id: uuid.UUID,
    target_patient_id: uuid.UUID,
    reason: str,
    actor,
    request=None,
) -> PatientMergeEvent:
    """Merge source patient into target patient with locking and immutable merge audit."""
    if source_patient_id == target_patient_id:
        raise ValidationError("Source and target patients must be different.")

    ordered_ids = sorted([source_patient_id, target_patient_id], key=str)
    locked = {
        p.id: p
        for p in Patient.objects.select_for_update().filter(id__in=ordered_ids)
    }

    source = locked.get(source_patient_id)
    target = locked.get(target_patient_id)
    if source is None or target is None:
        raise NotFound("Source or target patient was not found.")

    if source.merged_into_id is not None:
        raise ConflictError("Source patient has already been merged.")
    if target.merged_into_id is not None:
        raise ConflictError("Target patient has already been merged into another record.")
    if source.hospital_id != target.hospital_id:
        raise ConflictError("Cannot merge patients across different hospitals.")

    # Move non-conflicting identifiers and contacts
    for ident in source.identifiers.all():
        ident.patient = target
        ident.updated_by = actor
        ident.save(update_fields=["patient", "updated_by", "updated_at"])

    for contact in source.contacts.all():
        contact.patient = target
        contact.updated_by = actor
        contact.save(update_fields=["patient", "updated_by", "updated_at"])

    source.is_active = False
    source.merged_into = target
    source.updated_by = actor
    source.version = source.version + 1
    source.save(update_fields=["is_active", "merged_into", "updated_by", "version", "updated_at"])

    merge_event = PatientMergeEvent.objects.create(
        source_patient=source,
        target_patient=target,
        reason=reason,
        approved_by=actor,
        merged_at=timezone.now(),
        created_by=actor,
        updated_by=actor,
    )

    record_audit_event(
        action="patient.merged",
        resource_type="patient",
        resource_id=str(target.id),
        actor=actor,
        request=request,
        changed_fields={
            "source_patient_id": str(source.id),
            "target_patient_id": str(target.id),
            "merge_event_id": str(merge_event.id),
        },
    )
    return merge_event
