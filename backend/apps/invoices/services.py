"""Transactional services for Invoices: server-side pricing, numbering, posting, void, and adjustments."""
import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.core.audit import record_audit_event
from apps.core.exceptions import ConflictError
from apps.invoices.models import Invoice, InvoiceAdjustment, InvoiceLine
from apps.patients.models import Patient
from apps.reception.models import Visit
from apps.settings_catalog.models import HospitalProfile, InvoiceSequence, ServiceCatalog, TaxCode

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


def _resolve_source(
    *,
    patient: Patient,
    visit_id: uuid.UUID | None,
    admission_id: uuid.UUID | None,
) -> tuple[Visit | None, uuid.UUID | None, str]:
    if visit_id is not None and admission_id is not None:
        raise ValidationError({"source": "An invoice cannot be allocated to both an OPD visit and an IPD admission."})
    if visit_id is not None:
        visit = Visit.objects.filter(id=visit_id).first()
        if visit is None:
            raise ValidationError({"visit": "OPD visit not found."})
        if visit.patient_id != patient.id:
            raise ValidationError({"visit": "Selected OPD visit does not belong to this patient."})
        return visit, None, "opd"
    if admission_id is not None:
        return None, admission_id, "ipd"
    return None, None, "direct"


def _create_priced_line(
    *,
    invoice: Invoice,
    line_data: dict,
    sort_order: int,
    actor,
) -> InvoiceLine:
    quantity = Decimal(str(line_data.get("quantity", "1.00")))
    if quantity <= Decimal("0"):
        raise ValidationError({"lines": "Line quantity must be greater than zero."})

    discount_amount = _q(Decimal(str(line_data.get("discount_amount", "0.00"))))
    if discount_amount < Decimal("0.00"):
        raise ValidationError({"lines": "Line discount amount cannot be negative."})

    service_id = line_data.get("service_catalog")
    service = None
    tax_code = None

    if service_id is not None:
        service = ServiceCatalog.objects.select_related("tax_code").filter(id=service_id, is_active=True).first()
        if service is None:
            raise ValidationError({"lines": "Referenced service catalog item not found or inactive."})
        unit_price = _q(service.base_fee)
        description = (line_data.get("description_snapshot") or "").strip() or service.name
        if service.tax_code and service.tax_code.is_active:
            tax_code = service.tax_code
    else:
        description = (line_data.get("description_snapshot") or "").strip()
        if not description:
            raise ValidationError({"lines": "Custom line items require a description."})
        raw_price = line_data.get("unit_price")
        if raw_price is None:
            raise ValidationError({"lines": "Custom line items require a unit_price."})
        unit_price = _q(Decimal(str(raw_price)))
        if unit_price < Decimal("0.00"):
            raise ValidationError({"lines": "Unit price cannot be negative."})
        tax_code_id = line_data.get("tax_code")
        if tax_code_id is not None:
            tax_code = TaxCode.objects.filter(id=tax_code_id, is_active=True).first()
            if tax_code is None:
                raise ValidationError({"lines": "Referenced tax code not found or inactive."})

    tax_rate = _q(tax_code.rate_percent) if tax_code else Decimal("0.00")
    gross = _q(quantity * unit_price)
    if discount_amount > gross:
        raise ValidationError({"lines": f"Discount ({discount_amount}) cannot exceed line gross ({gross})."})

    taxable = gross - discount_amount
    tax_amount = _q((taxable * tax_rate) / Decimal("100"))
    line_total = _q(taxable + tax_amount)

    return InvoiceLine.objects.create(
        invoice=invoice,
        service_catalog=service,
        description_snapshot=description,
        quantity=quantity,
        unit_price=unit_price,
        discount_amount=discount_amount,
        tax_code=tax_code,
        tax_rate_snapshot=tax_rate,
        tax_amount=tax_amount,
        line_total=line_total,
        sort_order=sort_order,
        created_by=actor,
        updated_by=actor,
    )


def format_invoice_prefix(prefix: str, *, reference_date: date | None = None) -> str:
    """Expand {YYYY}, {MM}, and {DD} date placeholders in an invoice sequence prefix."""
    current = reference_date or timezone.localdate()
    return (
        (prefix or "")
        .replace("{YYYY}", f"{current.year:04d}")
        .replace("{MM}", f"{current.month:02d}")
        .replace("{DD}", f"{current.day:02d}")
    )


def _recalculate_invoice_totals(invoice: Invoice) -> Invoice:
    lines = list(invoice.lines.all())
    subtotal = Decimal("0.00")
    line_discount_total = Decimal("0.00")
    tax_total = Decimal("0.00")
    lines_net_total = Decimal("0.00")

    for line in lines:
        subtotal += _q(line.quantity * line.unit_price)
        line_discount_total += line.discount_amount
        tax_total += line.tax_amount
        lines_net_total += line.line_total

    subtotal = _q(subtotal)
    line_discount_total = _q(line_discount_total)
    tax_total = _q(tax_total)
    lines_net_total = _q(lines_net_total)

    invoice_discount = _q(invoice.invoice_discount_amount)
    if invoice_discount < Decimal("0.00"):
        raise ValidationError({"invoice_discount_amount": "Invoice discount cannot be negative."})
    if invoice_discount > lines_net_total:
        raise ValidationError({"invoice_discount_amount": "Invoice discount cannot exceed total of line items."})

    invoice.subtotal = subtotal
    invoice.discount_total = _q(line_discount_total + invoice_discount)
    invoice.tax_total = tax_total
    invoice.grand_total = _q(lines_net_total - invoice_discount)
    return invoice


@transaction.atomic
def create_draft_invoice(
    *,
    patient_id: uuid.UUID,
    hospital_id: uuid.UUID | None = None,
    visit_id: uuid.UUID | None = None,
    admission_id: uuid.UUID | None = None,
    invoice_discount_amount: Decimal = Decimal("0.00"),
    notes: str = "",
    lines: list[dict] | None = None,
    actor,
    request=None,
) -> Invoice:
    patient = Patient.objects.filter(id=patient_id).first()
    if patient is None:
        raise ValidationError({"patient": "Patient not found."})

    hospital = _resolve_hospital(hospital_id)
    visit, resolved_admission_id, source_type = _resolve_source(
        patient=patient,
        visit_id=visit_id,
        admission_id=admission_id,
    )

    invoice = Invoice.objects.create(
        hospital=hospital,
        patient=patient,
        visit=visit,
        admission_id=resolved_admission_id,
        source_type=source_type,
        status="draft",
        currency=hospital.currency,
        invoice_discount_amount=_q(Decimal(str(invoice_discount_amount or "0.00"))),
        notes=notes or "",
        created_by=actor,
        updated_by=actor,
    )

    for idx, line_data in enumerate(lines or []):
        _create_priced_line(invoice=invoice, line_data=line_data, sort_order=idx, actor=actor)

    _recalculate_invoice_totals(invoice)
    invoice.save()

    record_audit_event(
        action="invoice.draft_created",
        resource_type="invoice",
        resource_id=str(invoice.id),
        actor=actor,
        request=request,
        changed_fields={
            "patient_id": str(patient.id),
            "source_type": source_type,
            "grand_total": str(invoice.grand_total),
        },
    )
    return invoice


@transaction.atomic
def update_draft_invoice(
    *,
    invoice_id: uuid.UUID,
    validated_data: dict,
    actor,
    request=None,
) -> Invoice:
    locked = Invoice.objects.select_for_update().select_related("patient", "hospital").filter(id=invoice_id).first()
    if locked is None:
        raise NotFound("Invoice not found.")
    if locked.status != "draft":
        raise ConflictError("Posted or voided invoices are immutable and cannot be edited.")

    if "visit" in validated_data or "admission_id" in validated_data:
        visit_id = validated_data.get("visit", locked.visit_id)
        admission_id = validated_data.get("admission_id", locked.admission_id)
        if "visit" in validated_data and validated_data["visit"] is not None:
            admission_id = None
        elif "admission_id" in validated_data and validated_data["admission_id"] is not None:
            visit_id = None
        visit, resolved_admission_id, source_type = _resolve_source(
            patient=locked.patient,
            visit_id=visit_id,
            admission_id=admission_id,
        )
        locked.visit = visit
        locked.admission_id = resolved_admission_id
        locked.source_type = source_type

    if "notes" in validated_data:
        locked.notes = validated_data["notes"]

    if "invoice_discount_amount" in validated_data:
        locked.invoice_discount_amount = _q(Decimal(str(validated_data["invoice_discount_amount"])))

    if "lines" in validated_data:
        InvoiceLine.objects.filter(invoice=locked).delete()
        for idx, line_data in enumerate(validated_data["lines"]):
            _create_priced_line(invoice=locked, line_data=line_data, sort_order=idx, actor=actor)

    _recalculate_invoice_totals(locked)
    locked.updated_by = actor
    locked.version += 1
    locked.save()

    record_audit_event(
        action="invoice.draft_updated",
        resource_type="invoice",
        resource_id=str(locked.id),
        actor=actor,
        request=request,
        changed_fields={"grand_total": str(locked.grand_total), "version": locked.version},
    )
    return locked


@transaction.atomic
def post_invoice(
    *,
    invoice_id: uuid.UUID,
    idempotency_key: str | None = None,
    actor,
    request=None,
) -> Invoice:
    clean_key = (idempotency_key or "").strip() or None
    if clean_key:
        existing = Invoice.objects.filter(post_idempotency_key=clean_key).first()
        if existing is not None:
            if existing.id == invoice_id:
                return existing
            raise ConflictError("Idempotency key has already been used for another invoice.")

    locked = Invoice.objects.select_for_update().select_related("hospital").filter(id=invoice_id).first()
    if locked is None:
        raise NotFound("Invoice not found.")
    if locked.status != "draft":
        raise ConflictError(f"Cannot post invoice in status '{locked.status}'.")
    if not locked.lines.exists():
        raise ValidationError({"lines": "Cannot post an invoice without at least one line item."})

    _recalculate_invoice_totals(locked)

    sequence = (
        InvoiceSequence.objects.select_for_update()
        .filter(hospital=locked.hospital, is_active=True)
        .order_by("-financial_year")
        .first()
    )
    if sequence is None:
        raise ValidationError({"invoice_sequence": "No active invoice sequence configured for this hospital."})

    resolved_prefix = format_invoice_prefix(sequence.prefix)
    assigned_number = f"{resolved_prefix}{sequence.next_number:06d}"
    sequence.next_number += 1
    sequence.updated_by = actor
    sequence.version += 1
    sequence.save(update_fields=["next_number", "updated_by", "version", "updated_at"])

    locked.invoice_number = assigned_number
    locked.status = "posted"
    locked.posted_at = timezone.now()
    locked.posted_by = actor
    locked.post_idempotency_key = clean_key
    locked.updated_by = actor
    locked.version += 1
    locked.save()

    record_audit_event(
        action="invoice.posted",
        resource_type="invoice",
        resource_id=str(locked.id),
        actor=actor,
        request=request,
        changed_fields={
            "invoice_number": assigned_number,
            "grand_total": str(locked.grand_total),
        },
    )
    return locked


def _generate_adjustment_number(adjustment_type: str) -> str:
    prefix = "CN" if adjustment_type == "credit_note" else "DN"
    date_part = timezone.localdate().strftime("%Y%m%d")
    return f"{prefix}-{date_part}-{uuid.uuid4().hex[:6].upper()}"


@transaction.atomic
def void_invoice(
    *,
    invoice_id: uuid.UUID,
    reason: str,
    actor,
    request=None,
) -> Invoice:
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise ValidationError({"reason": "A void reason is required."})

    locked = Invoice.objects.select_for_update().filter(id=invoice_id).first()
    if locked is None:
        raise NotFound("Invoice not found.")
    if locked.status == "voided":
        raise ConflictError("Invoice is already voided.")

    if locked.status == "posted" and locked.net_total > Decimal("0.00"):
        credit_amount = locked.net_total
        InvoiceAdjustment.objects.create(
            invoice=locked,
            adjustment_type="credit_note",
            adjustment_number=_generate_adjustment_number("credit_note"),
            amount=credit_amount,
            reason=f"Void invoice: {clean_reason}",
            status="posted",
            issued_by=actor,
            created_by=actor,
            updated_by=actor,
        )
        locked.adjustment_total = _q(locked.adjustment_total - credit_amount)

    locked.status = "voided"
    locked.void_reason = clean_reason
    locked.voided_at = timezone.now()
    locked.voided_by = actor
    locked.updated_by = actor
    locked.version += 1
    locked.save()

    record_audit_event(
        action="invoice.voided",
        resource_type="invoice",
        resource_id=str(locked.id),
        actor=actor,
        request=request,
        changed_fields={"reason": clean_reason, "adjustment_total": str(locked.adjustment_total)},
    )
    return locked


@transaction.atomic
def create_invoice_adjustment(
    *,
    invoice_id: uuid.UUID,
    adjustment_type: str,
    amount: Decimal,
    reason: str,
    actor,
    request=None,
) -> InvoiceAdjustment:
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise ValidationError({"reason": "Adjustment reason is required."})

    resolved_amount = _q(Decimal(str(amount)))
    if resolved_amount <= Decimal("0.00"):
        raise ValidationError({"amount": "Adjustment amount must be greater than zero."})

    locked = Invoice.objects.select_for_update().filter(id=invoice_id).first()
    if locked is None:
        raise NotFound("Invoice not found.")
    if locked.status != "posted":
        raise ConflictError("Adjustments can only be issued against posted invoices.")

    if adjustment_type == "credit_note":
        if resolved_amount > locked.net_total:
            raise ValidationError(
                {"amount": f"Credit note ({resolved_amount}) cannot exceed remaining net total ({locked.net_total})."}
            )
        locked.adjustment_total = _q(locked.adjustment_total - resolved_amount)
    elif adjustment_type == "debit_note":
        locked.adjustment_total = _q(locked.adjustment_total + resolved_amount)
    else:
        raise ValidationError({"adjustment_type": "Invalid adjustment type."})

    adjustment = InvoiceAdjustment.objects.create(
        invoice=locked,
        adjustment_type=adjustment_type,
        adjustment_number=_generate_adjustment_number(adjustment_type),
        amount=resolved_amount,
        reason=clean_reason,
        status="posted",
        issued_by=actor,
        created_by=actor,
        updated_by=actor,
    )

    locked.updated_by = actor
    locked.version += 1
    locked.save(update_fields=["adjustment_total", "updated_by", "version", "updated_at"])

    record_audit_event(
        action=f"invoice.{adjustment_type}_issued",
        resource_type="invoice",
        resource_id=str(locked.id),
        actor=actor,
        request=request,
        changed_fields={
            "adjustment_number": adjustment.adjustment_number,
            "amount": str(resolved_amount),
            "net_total": str(locked.net_total),
        },
    )
    return adjustment
