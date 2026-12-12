"""IPD Vital Signs services: configurable unit validation, amendments, and ABDM FHIR Observation mapping."""
import uuid
from decimal import Decimal

from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.core.audit import record_audit_event
from apps.core.exceptions import ConflictError
from apps.ipd.models import IPDAdmission, IPDVitalSign, IPDVitalSignAmendment
from apps.settings_catalog.models import VitalSignDefinition


def _validate_vital_values(
    *,
    defn: VitalSignDefinition,
    value_numeric: Decimal | None,
    systolic_value: Decimal | None,
    diastolic_value: Decimal | None,
    unit: str,
) -> tuple[str, Decimal | None, Decimal | None, Decimal | None]:
    resolved_unit = (unit or defn.default_unit).strip()
    allowed = list(defn.allowed_units or [])
    if defn.default_unit and defn.default_unit not in allowed:
        allowed.append(defn.default_unit)
    if allowed and resolved_unit not in allowed:
        raise ValidationError({"unit": f"Unit '{resolved_unit}' is not allowed for {defn.code}. Allowed: {allowed}"})

    if defn.data_type == "bp_pair":
        if systolic_value is None or diastolic_value is None:
            raise ValidationError({"systolic_value": "Both systolic and diastolic values are required for BP."})
        if systolic_value <= 0 or diastolic_value <= 0:
            raise ValidationError({"systolic_value": "BP values must be positive."})
        if systolic_value <= diastolic_value:
            raise ValidationError({"systolic_value": "Systolic BP must be greater than diastolic BP."})
        return resolved_unit, None, systolic_value, diastolic_value

    if value_numeric is None:
        raise ValidationError({"value_numeric": f"A numeric value is required for {defn.label}."})

    if defn.min_value is not None and value_numeric < defn.min_value:
        raise ValidationError({"value_numeric": f"{defn.label} must be >= {defn.min_value} {resolved_unit}."})
    if defn.max_value is not None and value_numeric > defn.max_value:
        raise ValidationError({"value_numeric": f"{defn.label} must be <= {defn.max_value} {resolved_unit}."})

    return resolved_unit, value_numeric, None, None


@transaction.atomic
def record_ipd_vital(
    *,
    admission_id: uuid.UUID,
    vital_definition_id: uuid.UUID,
    value_numeric: Decimal | None = None,
    systolic_value: Decimal | None = None,
    diastolic_value: Decimal | None = None,
    unit: str = "",
    effective_at=None,
    note: str = "",
    actor,
    request=None,
) -> IPDVitalSign:
    admission = IPDAdmission.objects.select_related("patient").filter(id=admission_id).first()
    if admission is None:
        raise NotFound("IPD admission not found.")
    if admission.status not in ("admitted", "discharge_ready"):
        raise ConflictError(f"Cannot record vitals for admission in status '{admission.status}'.")

    defn = VitalSignDefinition.objects.filter(id=vital_definition_id, is_active=True).first()
    if defn is None:
        raise ValidationError({"vital_definition": "Vital sign definition not found or inactive."})

    resolved_unit, val_num, sys_val, dia_val = _validate_vital_values(
        defn=defn,
        value_numeric=value_numeric,
        systolic_value=systolic_value,
        diastolic_value=diastolic_value,
        unit=unit,
    )

    vital = IPDVitalSign.objects.create(
        patient=admission.patient,
        admission=admission,
        vital_definition=defn,
        vital_code_snapshot=defn.code,
        vital_label_snapshot=defn.label,
        value_numeric=val_num,
        systolic_value=sys_val,
        diastolic_value=dia_val,
        unit_snapshot=resolved_unit,
        ucum_code_snapshot=defn.ucum_code,
        effective_at=effective_at or timezone.now(),
        recorded_by=actor,
        note=note or "",
        created_by=actor,
        updated_by=actor,
    )

    record_audit_event(
        action="ipd.vital_recorded",
        resource_type="ipd_vital_sign",
        resource_id=str(vital.id),
        actor=actor,
        request=request,
        changed_fields={
            "admission_id": str(admission.id),
            "vital_code": defn.code,
            "unit": resolved_unit,
        },
    )
    return vital


@transaction.atomic
def amend_ipd_vital(
    *,
    vital_id: uuid.UUID,
    value_numeric: Decimal | None = None,
    systolic_value: Decimal | None = None,
    diastolic_value: Decimal | None = None,
    unit: str = "",
    note: str = "",
    reason: str,
    actor,
    request=None,
) -> IPDVitalSign:
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise ValidationError({"reason": "Amendment reason is required."})

    vital = IPDVitalSign.objects.select_for_update().select_related("vital_definition").filter(id=vital_id).first()
    if vital is None:
        raise NotFound("Vital sign reading not found.")

    defn = vital.vital_definition
    resolved_unit, val_num, sys_val, dia_val = _validate_vital_values(
        defn=defn,
        value_numeric=value_numeric if value_numeric is not None else vital.value_numeric,
        systolic_value=systolic_value if systolic_value is not None else vital.systolic_value,
        diastolic_value=diastolic_value if diastolic_value is not None else vital.diastolic_value,
        unit=unit or vital.unit_snapshot,
    )

    last_ver = vital.amendments.aggregate(max_v=Max("version_number"))["max_v"] or 0
    IPDVitalSignAmendment.objects.create(
        vital_sign=vital,
        version_number=last_ver + 1,
        previous_value_numeric=vital.value_numeric,
        previous_systolic=vital.systolic_value,
        previous_diastolic=vital.diastolic_value,
        previous_unit=vital.unit_snapshot,
        previous_note=vital.note,
        reason=clean_reason,
        amended_by=actor,
        created_by=actor,
        updated_by=actor,
    )

    vital.value_numeric = val_num
    vital.systolic_value = sys_val
    vital.diastolic_value = dia_val
    vital.unit_snapshot = resolved_unit
    if note is not None:
        vital.note = note
    vital.updated_by = actor
    vital.version += 1
    vital.save()

    record_audit_event(
        action="ipd.vital_amended",
        resource_type="ipd_vital_sign",
        resource_id=str(vital.id),
        actor=actor,
        request=request,
        changed_fields={"reason": clean_reason, "version_number": last_ver + 1},
    )
    return vital


def to_fhir_observation(vital: IPDVitalSign) -> dict:
    """Map an IPDVitalSign reading to an ABDM-compatible FHIR Observation resource."""
    obs = {
        "resourceType": "Observation",
        "id": str(vital.id),
        "status": "final",
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                        "code": "vital-signs",
                        "display": "Vital Signs",
                    }
                ]
            }
        ],
        "code": {
            "coding": [
                {
                    "system": "http://loinc.org" if vital.vital_definition.loinc_code else "urn:hospital:vitals",
                    "code": vital.vital_definition.loinc_code or vital.vital_code_snapshot,
                    "display": vital.vital_label_snapshot,
                }
            ],
            "text": vital.vital_label_snapshot,
        },
        "subject": {"reference": f"Patient/{vital.patient_id}"},
        "encounter": {"reference": f"Encounter/{vital.admission_id}"},
        "effectiveDateTime": vital.effective_at.isoformat(),
    }

    if vital.vital_definition.data_type == "bp_pair":
        obs["component"] = [
            {
                "code": {"text": "Systolic blood pressure"},
                "valueQuantity": {
                    "value": float(vital.systolic_value),
                    "unit": vital.unit_snapshot,
                    "system": "http://unitsofmeasure.org",
                    "code": vital.ucum_code_snapshot or "mm[Hg]",
                },
            },
            {
                "code": {"text": "Diastolic blood pressure"},
                "valueQuantity": {
                    "value": float(vital.diastolic_value),
                    "unit": vital.unit_snapshot,
                    "system": "http://unitsofmeasure.org",
                    "code": vital.ucum_code_snapshot or "mm[Hg]",
                },
            },
        ]
    elif vital.value_numeric is not None:
        obs["valueQuantity"] = {
            "value": float(vital.value_numeric),
            "unit": vital.unit_snapshot,
            "system": "http://unitsofmeasure.org",
            "code": vital.ucum_code_snapshot or vital.unit_snapshot,
        }

    return obs
