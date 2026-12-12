"""Automatic OPD/Appointment Invoice generation."""
import uuid
from decimal import Decimal

from django.db import transaction
from rest_framework.exceptions import NotFound

from apps.core.audit import record_audit_event
from apps.core.exceptions import ConflictError
from apps.invoices.models import Invoice, InvoiceLine
from apps.invoices.services import _create_priced_line, _recalculate_invoice_totals, post_invoice
from apps.opd.models import OPDEncounter
from apps.reception.models import Appointment
from apps.settings_catalog.models import InvoiceSequence


@transaction.atomic
def generate_invoice_for_appointment(
    *,
    appointment_id: uuid.UUID,
    post_immediately: bool = True,
    actor,
    request=None,
) -> Invoice:
    """Create (and optionally post) an OPD consultation invoice when an appointment is created."""
    appt = (
        Appointment.objects.select_for_update(of=("self",))
        .select_related("patient", "department", "department__hospital", "doctor")
        .filter(id=appointment_id)
        .first()
    )
    if appt is None:
        raise NotFound("Appointment not found.")

    existing = (
        Invoice.objects.select_for_update()
        .filter(appointment=appt)
        .exclude(status="voided")
        .first()
    )
    if existing is not None:
        if post_immediately and existing.status == "draft":
            return post_invoice(
                invoice_id=existing.id,
                idempotency_key=f"appt-auto-{appt.id}",
                actor=actor,
                request=request,
            )
        return existing

    hospital = appt.department.hospital
    fee = appt.doctor.consultation_fee if (appt.doctor and appt.doctor.consultation_fee is not None) else Decimal("0.00")

    invoice = Invoice.objects.create(
        hospital=hospital,
        patient=appt.patient,
        appointment=appt,
        doctor=appt.doctor,
        source_type="opd",
        status="draft",
        currency=hospital.currency,
        notes=f"Appointment Consultation ({appt.department.name})",
        policy_snapshot={
            "generated_on": "appointment_created",
            "appointment_id": str(appt.id),
            "original_consultation_fee": f"{fee:.2f}",
        },
        created_by=actor,
        updated_by=actor,
    )

    doc_label = f"OPD Consultation — {appt.doctor.full_name}" if appt.doctor else "OPD Consultation"
    InvoiceLine.objects.create(
        invoice=invoice,
        line_type="consultation",
        description_snapshot=doc_label,
        quantity=Decimal("1.00"),
        unit_price=fee,
        discount_amount=Decimal("0.00"),
        tax_rate_snapshot=Decimal("0.00"),
        tax_amount=Decimal("0.00"),
        line_total=fee,
        sort_order=0,
        created_by=actor,
        updated_by=actor,
    )

    _recalculate_invoice_totals(invoice)
    invoice.save()

    record_audit_event(
        action="invoices.appointment_auto_created",
        resource_type="invoice",
        resource_id=str(invoice.id),
        actor=actor,
        request=request,
        changed_fields={
            "appointment_id": str(appt.id),
            "grand_total": str(invoice.grand_total),
        },
    )

    if post_immediately and InvoiceSequence.objects.filter(hospital=hospital, is_active=True).exists():
        return post_invoice(
            invoice_id=invoice.id,
            idempotency_key=f"appt-auto-{appt.id}",
            actor=actor,
            request=request,
        )

    return invoice


@transaction.atomic
def generate_opd_invoice_for_encounter(
    *,
    encounter_id: uuid.UUID,
    additional_lines: list[dict] | None = None,
    post_immediately: bool = True,
    actor,
    request=None,
) -> Invoice:
    encounter = (
        OPDEncounter.objects.select_for_update(of=("self",))
        .select_related("visit", "visit__department", "visit__department__hospital", "visit__appointment", "patient", "doctor")
        .filter(id=encounter_id)
        .first()
    )
    if encounter is None:
        raise NotFound("OPD encounter not found.")

    if encounter.status != "finalized":
        raise ConflictError("OPD invoice can only be generated after the encounter is finalized.")

    existing = Invoice.objects.select_for_update().filter(encounter=encounter).first()
    if existing is not None:
        if post_immediately and existing.status == "draft":
            return post_invoice(
                invoice_id=existing.id,
                idempotency_key=f"opd-auto-{encounter.id}",
                actor=actor,
                request=request,
            )
        return existing

    if encounter.visit.appointment_id is not None:
        appt_invoice = (
            Invoice.objects.select_for_update()
            .filter(appointment_id=encounter.visit.appointment_id)
            .exclude(status="voided")
            .first()
        )
        if appt_invoice is not None:
            changed = False
            if appt_invoice.visit_id is None:
                appt_invoice.visit = encounter.visit
                changed = True
            if appt_invoice.encounter_id is None:
                appt_invoice.encounter = encounter
                changed = True
            if changed:
                appt_invoice.updated_by = actor
                appt_invoice.save(update_fields=["visit", "encounter", "updated_by", "updated_at"])
            if post_immediately and appt_invoice.status == "draft" and InvoiceSequence.objects.filter(
                hospital=appt_invoice.hospital, is_active=True
            ).exists():
                return post_invoice(
                    invoice_id=appt_invoice.id,
                    idempotency_key=f"appt-auto-{encounter.visit.appointment_id}",
                    actor=actor,
                    request=request,
                )
            return appt_invoice

    hospital = encounter.visit.department.hospital
    orig_fee = encounter.original_consultation_fee or Decimal("0.00")
    waiver = encounter.revisit_waiver_amount or Decimal("0.00")

    policy_snapshot = {
        "is_free_revisit": encounter.is_free_revisit,
        "revisit_policy_version": encounter.revisit_policy_version,
        "original_consultation_fee": f"{orig_fee:.2f}",
        "revisit_waiver_amount": f"{waiver:.2f}",
        "effective_consultation_fee": f"{encounter.effective_consultation_fee:.2f}",
        "anchor_encounter_id": str(encounter.anchor_encounter_id) if encounter.anchor_encounter_id else None,
        "fee_override_reason": encounter.fee_override_reason,
    }

    invoice = Invoice.objects.create(
        hospital=hospital,
        patient=encounter.patient,
        visit=encounter.visit,
        encounter=encounter,
        appointment=encounter.visit.appointment,
        doctor=encounter.doctor,
        source_type="opd",
        status="draft",
        currency=hospital.currency,
        notes=f"OPD Consultation ({encounter.visit.visit_number})",
        policy_snapshot=policy_snapshot,
        created_by=actor,
        updated_by=actor,
    )

    doc_label = f"OPD Consultation — {encounter.doctor.full_name}" if encounter.doctor else "OPD Consultation"
    if encounter.is_free_revisit:
        doc_label = f"{doc_label} (Free Revisit Waiver)"

    InvoiceLine.objects.create(
        invoice=invoice,
        line_type="consultation",
        description_snapshot=doc_label,
        quantity=Decimal("1.00"),
        unit_price=orig_fee,
        discount_amount=waiver,
        tax_rate_snapshot=Decimal("0.00"),
        tax_amount=Decimal("0.00"),
        line_total=max(Decimal("0.00"), orig_fee - waiver),
        sort_order=0,
        created_by=actor,
        updated_by=actor,
    )

    for idx, line_data in enumerate(additional_lines or [], start=1):
        _create_priced_line(invoice=invoice, line_data=line_data, sort_order=idx, actor=actor)

    _recalculate_invoice_totals(invoice)
    invoice.save()

    record_audit_event(
        action="invoices.opd_auto_created",
        resource_type="invoice",
        resource_id=str(invoice.id),
        actor=actor,
        request=request,
        changed_fields={
            "encounter_id": str(encounter.id),
            "grand_total": str(invoice.grand_total),
            "is_free_revisit": encounter.is_free_revisit,
        },
    )

    if post_immediately and InvoiceSequence.objects.filter(hospital=hospital, is_active=True).exists():
        return post_invoice(
            invoice_id=invoice.id,
            idempotency_key=f"opd-auto-{encounter.id}",
            actor=actor,
            request=request,
        )

    return invoice
