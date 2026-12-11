"""Transactional services for Discharge planning, clearances, final invoice review, completion, and amendments."""
import uuid
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Max, Sum
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.core.audit import record_audit_event
from apps.core.exceptions import ConflictError
from apps.discharge.models import Discharge, DischargeAmendment
from apps.invoices.models import Invoice
from apps.invoices.services import create_draft_invoice
from apps.ipd.models import BedAssignment, IPDAdmission, IPDDailyCharge
from apps.settings_catalog.models import Bed


def _get_ipd_financial_summary(admission: IPDAdmission) -> dict:
    unbilled_qs = IPDDailyCharge.objects.filter(admission=admission, status="captured")
    unbilled_count = unbilled_qs.count()
    unbilled_total = unbilled_qs.aggregate(total=Sum("line_total"))["total"] or Decimal("0.00")

    ipd_invoices = list(
        Invoice.objects.filter(admission_id=admission.id)
        .exclude(status="voided")
        .prefetch_related("payment_allocations")
        .order_by("-created_at")
    )
    draft_count = sum(1 for inv in ipd_invoices if inv.status == "draft")
    posted_invoices = []
    outstanding = Decimal("0.00")

    for inv in ipd_invoices:
        if inv.status != "posted":
            continue
        paid = inv.payment_allocations.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        balance = max(Decimal("0.00"), inv.net_total - paid)
        outstanding += balance
        posted_invoices.append(
            {
                "id": str(inv.id),
                "invoice_number": inv.invoice_number,
                "net_total": f"{inv.net_total:.2f}",
                "paid_amount": f"{paid:.2f}",
                "balance_due": f"{balance:.2f}",
            }
        )

    return {
        "unbilled_charges_count": unbilled_count,
        "unbilled_charges_total": f"{unbilled_total:.2f}",
        "draft_invoices_count": draft_count,
        "posted_invoices": posted_invoices,
        "ipd_outstanding_balance": f"{outstanding:.2f}",
        "is_settled": unbilled_count == 0 and draft_count == 0 and outstanding == Decimal("0.00"),
    }


@transaction.atomic
def create_discharge_plan(
    *,
    admission_id: uuid.UUID,
    planned_at=None,
    summary: str = "",
    instructions: str = "",
    follow_up_plan: str = "",
    require_financial_clearance: bool | None = None,
    actor,
    request=None,
) -> Discharge:
    admission = IPDAdmission.objects.select_for_update().filter(id=admission_id).first()
    if admission is None:
        raise ValidationError({"admission": "IPD admission not found."})
    if admission.status not in ("admitted", "discharge_ready"):
        raise ConflictError(f"Cannot plan discharge for admission in status '{admission.status}'.")
    if hasattr(admission, "discharge"):
        raise ConflictError("A discharge plan already exists for this admission.")

    policy_default = getattr(settings, "DISCHARGE_REQUIRE_FINANCIAL_CLEARANCE", True)
    req_fin = policy_default if require_financial_clearance is None else bool(require_financial_clearance)

    discharge = Discharge.objects.create(
        admission=admission,
        status="planned",
        planned_at=planned_at,
        summary=summary or "",
        instructions=instructions or "",
        follow_up_plan=follow_up_plan or "",
        require_financial_clearance=req_fin,
        created_by=actor,
        updated_by=actor,
    )

    record_audit_event(
        action="discharge.planned",
        resource_type="discharge",
        resource_id=str(discharge.id),
        actor=actor,
        request=request,
        changed_fields={"admission_id": str(admission.id), "require_financial_clearance": req_fin},
    )
    return discharge


@transaction.atomic
def update_discharge_plan(
    *,
    discharge_id: uuid.UUID,
    validated_data: dict,
    actor,
    request=None,
) -> Discharge:
    locked = Discharge.objects.select_for_update().select_related("admission").filter(id=discharge_id).first()
    if locked is None:
        raise NotFound("Discharge record not found.")
    if locked.status == "completed":
        raise ConflictError("Completed discharges are immutable; submit an amendment instead.")
    if locked.status == "cancelled":
        raise ConflictError("Cancelled discharges cannot be edited.")

    for field in (
        "planned_at",
        "summary",
        "instructions",
        "follow_up_plan",
        "clinical_cleared",
        "financial_cleared",
        "pharmacy_cleared",
        "require_financial_clearance",
    ):
        if field in validated_data:
            setattr(locked, field, validated_data[field])

    if (
        locked.summary.strip()
        and locked.instructions.strip()
        and locked.clinical_cleared
        and (not locked.require_financial_clearance or locked.financial_cleared)
    ):
        locked.status = "ready"
    else:
        locked.status = "planned"

    locked.updated_by = actor
    locked.version += 1
    locked.save()

    record_audit_event(
        action="discharge.updated",
        resource_type="discharge",
        resource_id=str(locked.id),
        actor=actor,
        request=request,
        changed_fields={"status": locked.status, "fields": list(validated_data.keys())},
    )
    return locked


@transaction.atomic
def generate_final_ipd_invoice(*, discharge_id: uuid.UUID, actor, request=None) -> Invoice:
    discharge = Discharge.objects.select_for_update().select_related("admission").filter(id=discharge_id).first()
    if discharge is None:
        raise NotFound("Discharge record not found.")
    if discharge.status == "completed":
        raise ConflictError("Discharge is already completed.")

    admission = discharge.admission
    charges = list(
        IPDDailyCharge.objects.select_for_update()
        .select_related("service_catalog")
        .filter(admission=admission, status="captured")
        .order_by("service_date", "created_at")
    )
    if not charges:
        raise ValidationError({"charges": "No unbilled captured daily charges found for this admission."})

    lines = [
        {
            "service_catalog": chg.service_catalog_id,
            "description_snapshot": f"{chg.service_catalog.name} ({chg.service_date})",
            "quantity": chg.quantity,
        }
        for chg in charges
    ]
    invoice = create_draft_invoice(
        patient_id=admission.patient_id,
        hospital_id=admission.hospital_id,
        admission_id=admission.id,
        notes=f"Final IPD invoice for {admission.admission_number}",
        lines=lines,
        actor=actor,
        request=request,
    )

    for chg in charges:
        chg.status = "billed"
        chg.updated_by = actor
        chg.version += 1
        chg.save(update_fields=["status", "updated_by", "version", "updated_at"])

    record_audit_event(
        action="discharge.final_invoice_generated",
        resource_type="discharge",
        resource_id=str(discharge.id),
        actor=actor,
        request=request,
        changed_fields={"invoice_id": str(invoice.id), "charge_count": len(charges)},
    )
    return invoice


@transaction.atomic
def complete_discharge(*, discharge_id: uuid.UUID, actor, request=None) -> Discharge:
    discharge = Discharge.objects.select_for_update().filter(id=discharge_id).first()
    if discharge is None:
        raise NotFound("Discharge record not found.")
    if discharge.status == "completed":
        raise ConflictError("Discharge has already been completed.")
    if discharge.status == "cancelled":
        raise ConflictError("Cancelled discharge cannot be completed.")

    admission = IPDAdmission.objects.select_for_update().filter(id=discharge.admission_id).first()
    if admission.status == "discharged":
        raise ConflictError("Admission is already discharged.")
    if admission.status not in ("admitted", "discharge_ready"):
        raise ConflictError(f"Cannot complete discharge for admission in status '{admission.status}'.")

    # Validate required clinical content & clearances
    errors = {}
    if not discharge.summary.strip():
        errors["summary"] = "Clinical discharge summary is required."
    if not discharge.instructions.strip():
        errors["instructions"] = "Discharge instructions are required."
    if not discharge.clinical_cleared:
        errors["clinical_cleared"] = "Clinical clearance is required before discharge."

    fin = _get_ipd_financial_summary(admission)
    if discharge.require_financial_clearance:
        if not discharge.financial_cleared:
            errors["financial_cleared"] = "Financial clearance is required by hospital policy."
        if fin["unbilled_charges_count"] > 0:
            errors["unbilled_charges"] = "All captured IPD daily charges must be billed before discharge."
        if fin["draft_invoices_count"] > 0:
            errors["draft_invoices"] = "All draft IPD invoices must be posted or voided before discharge."
        if Decimal(fin["ipd_outstanding_balance"]) > Decimal("0.00"):
            errors["outstanding_balance"] = (
                f"Outstanding IPD balance ({fin['ipd_outstanding_balance']}) must be settled before discharge."
            )

    if errors:
        raise ValidationError(errors)

    now = timezone.now()

    # Release active bed assignment & bed atomically (exactly once)
    active_assignment = (
        BedAssignment.objects.select_for_update()
        .filter(admission=admission, end_at__isnull=True)
        .first()
    )
    if active_assignment is not None:
        active_assignment.end_at = now
        active_assignment.updated_by = actor
        active_assignment.version += 1
        active_assignment.save(update_fields=["end_at", "updated_by", "version", "updated_at"])

        bed = Bed.objects.select_for_update().get(id=active_assignment.bed_id)
        if bed.status == "occupied":
            bed.status = "available"
            bed.updated_by = actor
            bed.version += 1
            bed.save(update_fields=["status", "updated_by", "version", "updated_at"])

    admission.status = "discharged"
    admission.discharged_at = now
    admission.current_bed = None
    admission.updated_by = actor
    admission.version += 1
    admission.save(update_fields=["status", "discharged_at", "current_bed", "updated_by", "version", "updated_at"])

    discharge.status = "completed"
    discharge.discharged_at = now
    discharge.authorized_by = actor
    discharge.authorized_at = now
    discharge.updated_by = actor
    discharge.version += 1
    discharge.save()

    record_audit_event(
        action="discharge.completed",
        resource_type="discharge",
        resource_id=str(discharge.id),
        actor=actor,
        request=request,
        changed_fields={
            "admission_id": str(admission.id),
            "admission_number": admission.admission_number,
            "bed_released": active_assignment is not None,
        },
    )
    return discharge


@transaction.atomic
def amend_completed_discharge(
    *,
    discharge_id: uuid.UUID,
    summary: str,
    instructions: str,
    follow_up_plan: str = "",
    reason: str,
    actor,
    request=None,
) -> DischargeAmendment:
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise ValidationError({"reason": "Amendment reason is required."})

    discharge = Discharge.objects.select_for_update().filter(id=discharge_id).first()
    if discharge is None:
        raise NotFound("Discharge record not found.")
    if discharge.status != "completed":
        raise ConflictError("Only completed discharges can be amended.")

    last_version = discharge.amendments.aggregate(max_v=Max("version_number"))["max_v"] or 0
    if last_version == 0:
        # Preserve original completed version as v1 before recording v2
        DischargeAmendment.objects.create(
            discharge=discharge,
            version_number=1,
            summary=discharge.summary,
            instructions=discharge.instructions,
            follow_up_plan=discharge.follow_up_plan,
            reason="Initial completed discharge summary",
            author=discharge.authorized_by or actor,
            authored_at=discharge.discharged_at or timezone.now(),
            created_by=actor,
            updated_by=actor,
        )
        next_version = 2
    else:
        next_version = last_version + 1

    amendment = DischargeAmendment.objects.create(
        discharge=discharge,
        version_number=next_version,
        summary=summary,
        instructions=instructions,
        follow_up_plan=follow_up_plan,
        reason=clean_reason,
        author=actor,
        authored_at=timezone.now(),
        created_by=actor,
        updated_by=actor,
    )

    discharge.summary = summary
    discharge.instructions = instructions
    discharge.follow_up_plan = follow_up_plan
    discharge.updated_by = actor
    discharge.version += 1
    discharge.save(update_fields=["summary", "instructions", "follow_up_plan", "updated_by", "version", "updated_at"])

    record_audit_event(
        action="discharge.amended",
        resource_type="discharge",
        resource_id=str(discharge.id),
        actor=actor,
        request=request,
        changed_fields={"version_number": next_version, "reason": clean_reason},
    )
    return amendment
