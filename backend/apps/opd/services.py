"""Transactional services for OPD Encounters."""
import uuid

from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.core.audit import record_audit_event
from apps.core.exceptions import ConflictError
from apps.opd.models import ClinicalNoteVersion, ClinicalObservation, OPDEncounter
from apps.patients.services import record_patient_visit
from apps.reception.models import Visit
from apps.settings_catalog.models import DoctorProfile


def check_encounter_object_access(*, user, encounter: OPDEncounter) -> None:
    """Enforce object-level doctor/delegation check when user is bound to a DoctorProfile."""
    if user.is_superuser or user.has_crm_permission("opd.manage_all"):
        return
    doc_profile = getattr(user, "doctor_profile", None)
    if doc_profile is not None and encounter.doctor_id is not None:
        if encounter.doctor_id == doc_profile.id:
            return
        from apps.doctor_portal.services import get_authorized_doctor_ids

        authorized_ids = get_authorized_doctor_ids(user) or []
        if encounter.doctor_id not in authorized_ids:
            raise PermissionDenied("You are not assigned to this OPD encounter.")


@transaction.atomic
def start_encounter_from_visit(
    *,
    visit_id: uuid.UUID,
    doctor_id: uuid.UUID | None = None,
    chief_complaint: str = "",
    actor,
    request=None,
) -> OPDEncounter:
    visit = Visit.objects.select_for_update().select_related("patient", "department").filter(id=visit_id).first()
    if visit is None:
        raise NotFound("Visit not found.")

    if visit.status not in ("checked_in", "in_consultation"):
        raise ConflictError(f"Cannot start OPD encounter for visit in status '{visit.status}'.")

    if hasattr(visit, "opd_encounter"):
        raise ConflictError("An OPD encounter already exists for this visit.")

    doctor = None
    effective_doctor_id = doctor_id or visit.assigned_doctor_id
    if effective_doctor_id is not None:
        doctor = DoctorProfile.objects.filter(id=effective_doctor_id, is_active=True).first()
        if doctor is None:
            raise ValidationError({"doctor": "Assigned doctor is invalid or inactive."})
        if doctor.department_id != visit.department_id:
            raise ValidationError({"doctor": "Doctor does not belong to the visit department."})

    visit.status = "in_consultation"
    if doctor is not None:
        visit.assigned_doctor = doctor
    visit.updated_by = actor
    visit.version += 1
    visit.save(update_fields=["status", "assigned_doctor", "updated_by", "version", "updated_at"])

    from apps.doctor_portal.revisit import evaluate_free_revisit

    revisit_info = evaluate_free_revisit(patient=visit.patient, doctor=doctor, visit=visit)

    encounter = OPDEncounter.objects.create(
        visit=visit,
        patient=visit.patient,
        doctor=doctor,
        chief_complaint=chief_complaint,
        original_consultation_fee=revisit_info["original_consultation_fee"],
        revisit_waiver_amount=revisit_info["revisit_waiver_amount"],
        effective_consultation_fee=revisit_info["effective_consultation_fee"],
        is_free_revisit=revisit_info["is_free_revisit"],
        revisit_policy_version=revisit_info["revisit_policy_version"],
        anchor_encounter=revisit_info["anchor_encounter"],
        status="in_progress",
        created_by=actor,
        updated_by=actor,
    )

    record_patient_visit(patient=visit.patient, visit_date=visit.visit_date, actor=actor)
    record_audit_event(
        action="opd.encounter_started",
        resource_type="opd_encounter",
        resource_id=str(encounter.id),
        actor=actor,
        request=request,
        changed_fields={"visit_id": str(visit.id), "patient_id": str(visit.patient_id)},
    )
    return encounter


@transaction.atomic
def override_encounter_fee(
    *,
    encounter: OPDEncounter,
    effective_consultation_fee,
    reason: str,
    actor,
    request=None,
) -> OPDEncounter:
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise ValidationError({"reason": "Fee override reason is required."})

    locked = OPDEncounter.objects.select_for_update().get(id=encounter.id)
    if locked.status == "finalized":
        raise ConflictError("Cannot override consultation fee after encounter is finalized.")

    if effective_consultation_fee > locked.original_consultation_fee and locked.original_consultation_fee > 0:
        raise ValidationError(
            {"effective_consultation_fee": "Override fee cannot exceed original consultation fee."}
        )

    locked.effective_consultation_fee = effective_consultation_fee
    locked.revisit_waiver_amount = max(
        locked.original_consultation_fee - effective_consultation_fee,
        0,
    )
    locked.is_free_revisit = effective_consultation_fee == 0 and locked.original_consultation_fee > 0
    locked.fee_override_reason = clean_reason
    locked.updated_by = actor
    locked.version += 1
    locked.save(
        update_fields=[
            "effective_consultation_fee",
            "revisit_waiver_amount",
            "is_free_revisit",
            "fee_override_reason",
            "updated_by",
            "version",
            "updated_at",
        ]
    )
    record_audit_event(
        action="opd.fee_overridden",
        resource_type="opd_encounter",
        resource_id=str(locked.id),
        actor=actor,
        request=request,
        changed_fields={
            "effective_consultation_fee": str(effective_consultation_fee),
            "reason": clean_reason,
        },
    )
    return locked


@transaction.atomic
def update_draft_encounter(
    *,
    encounter: OPDEncounter,
    validated_data: dict,
    actor,
    request=None,
) -> OPDEncounter:
    locked = OPDEncounter.objects.select_for_update().select_related("visit").get(id=encounter.id)
    check_encounter_object_access(user=actor, encounter=locked)

    if locked.status == "finalized":
        raise ConflictError("Finalized encounters cannot be edited directly; submit an amendment instead.")

    for attr, value in validated_data.items():
        setattr(locked, attr, value)
    locked.updated_by = actor
    locked.version += 1
    locked.save()

    if "doctor" in validated_data and locked.visit.assigned_doctor_id != locked.doctor_id:
        locked.visit.assigned_doctor = locked.doctor
        locked.visit.updated_by = actor
        locked.visit.save(update_fields=["assigned_doctor", "updated_by", "updated_at"])

    record_audit_event(
        action="opd.encounter_updated",
        resource_type="opd_encounter",
        resource_id=str(locked.id),
        actor=actor,
        request=request,
        changed_fields={"fields": list(validated_data.keys())},
    )
    return locked


@transaction.atomic
def record_observation(
    *,
    encounter: OPDEncounter,
    validated_data: dict,
    actor,
    request=None,
) -> ClinicalObservation:
    locked = OPDEncounter.objects.select_for_update().get(id=encounter.id)
    check_encounter_object_access(user=actor, encounter=locked)

    if locked.status == "finalized":
        raise ConflictError("Cannot add observations to a finalized encounter.")

    obs = ClinicalObservation.objects.create(
        encounter=locked,
        recorded_by=actor,
        created_by=actor,
        updated_by=actor,
        **validated_data,
    )
    record_audit_event(
        action="opd.observation_recorded",
        resource_type="opd_encounter",
        resource_id=str(locked.id),
        actor=actor,
        request=request,
        changed_fields={"code": obs.code},
    )
    return obs


@transaction.atomic
def finalize_encounter(*, encounter: OPDEncounter, actor, request=None) -> OPDEncounter:
    locked = OPDEncounter.objects.select_for_update().select_related("visit").get(id=encounter.id)
    check_encounter_object_access(user=actor, encounter=locked)

    if locked.status == "finalized":
        raise ConflictError("Encounter is already finalized.")

    now = timezone.now()
    locked.status = "finalized"
    locked.finalized_at = now
    locked.finalized_by = actor
    locked.updated_by = actor
    locked.version += 1
    locked.save(update_fields=["status", "finalized_at", "finalized_by", "updated_by", "version", "updated_at"])

    locked.visit.status = "completed"
    locked.visit.updated_by = actor
    locked.visit.version += 1
    locked.visit.save(update_fields=["status", "updated_by", "version", "updated_at"])

    ClinicalNoteVersion.objects.create(
        encounter=locked,
        version_number=1,
        content=locked.clinical_notes or locked.chief_complaint,
        diagnosis_summary=locked.diagnosis_summary,
        is_amendment=False,
        author=actor,
        is_finalized=True,
        created_by=actor,
        updated_by=actor,
    )

    record_audit_event(
        action="opd.encounter_finalized",
        resource_type="opd_encounter",
        resource_id=str(locked.id),
        actor=actor,
        request=request,
    )

    from apps.invoices.opd_auto import generate_opd_invoice_for_encounter
    from apps.settings_catalog.models import InvoiceSequence

    hospital = locked.visit.department.hospital
    if InvoiceSequence.objects.filter(hospital=hospital, is_active=True).exists():
        generate_opd_invoice_for_encounter(
            encounter_id=locked.id,
            post_immediately=True,
            actor=actor,
            request=request,
        )

    return locked


@transaction.atomic
def amend_finalized_encounter(
    *,
    encounter: OPDEncounter,
    content: str,
    diagnosis_summary: str,
    amendment_reason: str,
    actor,
    request=None,
) -> ClinicalNoteVersion:
    locked = OPDEncounter.objects.select_for_update().get(id=encounter.id)
    check_encounter_object_access(user=actor, encounter=locked)

    if locked.status != "finalized":
        raise ConflictError("Only finalized encounters can be amended.")

    last_version = (
        ClinicalNoteVersion.objects.filter(encounter=locked)
        .aggregate(max_v=Max("version_number"))
        .get("max_v")
        or 0
    )
    version = ClinicalNoteVersion.objects.create(
        encounter=locked,
        version_number=last_version + 1,
        content=content,
        diagnosis_summary=diagnosis_summary,
        is_amendment=True,
        amendment_reason=amendment_reason,
        author=actor,
        is_finalized=True,
        created_by=actor,
        updated_by=actor,
    )

    locked.clinical_notes = content
    if diagnosis_summary:
        locked.diagnosis_summary = diagnosis_summary
    locked.updated_by = actor
    locked.version += 1
    locked.save(update_fields=["clinical_notes", "diagnosis_summary", "updated_by", "version", "updated_at"])

    record_audit_event(
        action="opd.encounter_amended",
        resource_type="opd_encounter",
        resource_id=str(locked.id),
        actor=actor,
        request=request,
        changed_fields={"version_number": version.version_number},
    )
    return version
