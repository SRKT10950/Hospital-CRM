"""Transactional services for Billing, Payments, Allocations, Receipts, Refunds, and Reconciliation."""
import hashlib
import hmac
import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, NotFound, ValidationError

from apps.billing.models import Payment, PaymentAllocation, Receipt, Refund
from apps.core.audit import record_audit_event
from apps.core.exceptions import ConflictError
from apps.invoices.models import Invoice
from apps.patients.models import Patient
from apps.settings_catalog.models import HospitalProfile, PaymentMethod

TWO_PLACES = Decimal("0.01")
FORBIDDEN_PCI_KEYS = {"card_number", "cvv", "cvc", "pan", "card_pan", "security_code"}


def _q(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def reject_pci_fields(raw_data: dict | None) -> None:
    if not isinstance(raw_data, dict):
        return
    found = [k for k in raw_data.keys() if str(k).lower() in FORBIDDEN_PCI_KEYS]
    if found:
        raise ValidationError({"non_field_errors": f"Storing sensitive card fields ({', '.join(found)}) is forbidden."})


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


def _generate_receipt_number() -> str:
    return f"RCP-{timezone.localdate().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _generate_refund_number() -> str:
    return f"RFD-{timezone.localdate().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _invoice_allocated_total(invoice: Invoice) -> Decimal:
    total = invoice.payment_allocations.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    return _q(total)


def _apply_allocations(
    *,
    payment: Payment,
    allocations: list[dict],
    actor,
) -> Decimal:
    if not allocations:
        return Decimal("0.00")

    requested_total = Decimal("0.00")
    normalized: list[tuple[uuid.UUID, Decimal]] = []
    for item in allocations:
        amt = _q(Decimal(str(item["amount"])))
        if amt <= Decimal("0.00"):
            raise ValidationError({"allocations": "Allocation amount must be greater than zero."})
        requested_total += amt
        normalized.append((item["invoice"], amt))

    requested_total = _q(requested_total)
    available = payment.unallocated_amount
    if requested_total > available:
        raise ValidationError(
            {"allocations": f"Total allocation ({requested_total}) exceeds available payment balance ({available})."}
        )

    invoice_ids = sorted({str(inv_id) for inv_id, _ in normalized})
    locked_invoices = {
        str(inv.id): inv
        for inv in Invoice.objects.select_for_update().filter(id__in=invoice_ids)
    }

    running_allocated: dict[str, Decimal] = {}
    for inv_id, amt in normalized:
        key = str(inv_id)
        inv = locked_invoices.get(key)
        if inv is None:
            raise ValidationError({"allocations": f"Invoice {key} not found."})
        if inv.patient_id != payment.patient_id:
            raise ValidationError({"allocations": "Cannot allocate payment to an invoice belonging to another patient."})
        if inv.status != "posted":
            raise ConflictError(f"Cannot allocate payment to invoice in status '{inv.status}'.")

        already_paid = running_allocated.get(key)
        if already_paid is None:
            already_paid = _invoice_allocated_total(inv)
        balance_due = _q(inv.net_total - already_paid)
        if amt > balance_due:
            raise ValidationError(
                {
                    "allocations": (
                        f"Allocation ({amt}) exceeds remaining balance ({balance_due}) "
                        f"for invoice {inv.invoice_number or inv.id}."
                    )
                }
            )
        running_allocated[key] = _q(already_paid + amt)

        PaymentAllocation.objects.create(
            payment=payment,
            invoice=inv,
            amount=amt,
            allocated_by=actor,
            created_by=actor,
            updated_by=actor,
        )

    return requested_total


@transaction.atomic
def collect_payment(
    *,
    patient_id: uuid.UUID,
    payment_method_id: uuid.UUID,
    amount: Decimal,
    idempotency_key: str,
    hospital_id: uuid.UUID | None = None,
    external_reference: str = "",
    notes: str = "",
    allocations: list[dict] | None = None,
    actor,
    request=None,
) -> tuple[Payment, bool]:
    clean_key = (idempotency_key or "").strip()
    if not clean_key:
        raise ValidationError({"idempotency_key": "An idempotency key is required for payment collection."})

    resolved_amount = _q(Decimal(str(amount)))
    if resolved_amount <= Decimal("0.00"):
        raise ValidationError({"amount": "Payment amount must be greater than zero."})

    existing = Payment.objects.filter(idempotency_key=clean_key).first()
    if existing is not None:
        if existing.patient_id == patient_id and existing.amount == resolved_amount:
            return existing, True
        raise ConflictError("Idempotency key has already been used for a different payment.")

    patient = Patient.objects.filter(id=patient_id).first()
    if patient is None:
        raise ValidationError({"patient": "Patient not found."})

    method = PaymentMethod.objects.filter(id=payment_method_id, is_active=True).first()
    if method is None:
        raise ValidationError({"payment_method": "Payment method not found or inactive."})

    clean_ref = (external_reference or "").strip()
    if method.requires_reference and not clean_ref:
        raise ValidationError({"external_reference": f"External reference is required for {method.name}."})

    hospital = _resolve_hospital(hospital_id)

    payment = Payment.objects.create(
        hospital=hospital,
        patient=patient,
        payment_method=method,
        amount=resolved_amount,
        currency=hospital.currency,
        external_reference=clean_ref,
        status="completed",
        received_by=actor,
        idempotency_key=clean_key,
        notes=notes or "",
        created_by=actor,
        updated_by=actor,
    )

    allocated_total = _apply_allocations(payment=payment, allocations=allocations or [], actor=actor)

    Receipt.objects.create(
        payment=payment,
        receipt_number=_generate_receipt_number(),
        issued_by=actor,
        created_by=actor,
        updated_by=actor,
    )

    record_audit_event(
        action="billing.payment_collected",
        resource_type="payment",
        resource_id=str(payment.id),
        actor=actor,
        request=request,
        changed_fields={
            "patient_id": str(patient.id),
            "amount": str(resolved_amount),
            "allocated": str(allocated_total),
            "method": method.code,
        },
    )
    return payment, False


@transaction.atomic
def allocate_payment(
    *,
    payment_id: uuid.UUID,
    allocations: list[dict],
    actor,
    request=None,
) -> Payment:
    if not allocations:
        raise ValidationError({"allocations": "Provide at least one invoice allocation."})

    locked = Payment.objects.select_for_update().filter(id=payment_id).first()
    if locked is None:
        raise NotFound("Payment not found.")
    if locked.status not in ("completed", "partially_refunded"):
        raise ConflictError(f"Cannot allocate payment in status '{locked.status}'.")

    allocated_total = _apply_allocations(payment=locked, allocations=allocations, actor=actor)
    locked.updated_by = actor
    locked.version += 1
    locked.save(update_fields=["updated_by", "version", "updated_at"])

    record_audit_event(
        action="billing.payment_allocated",
        resource_type="payment",
        resource_id=str(locked.id),
        actor=actor,
        request=request,
        changed_fields={"allocated": str(allocated_total)},
    )
    return locked


def verify_webhook_signature(*, raw_body: bytes, signature_header: str | None) -> None:
    secret = getattr(settings, "PAYMENT_WEBHOOK_SECRET", "")
    if not secret:
        raise AuthenticationFailed("Payment webhook secret is not configured.")
    if not signature_header:
        raise AuthenticationFailed("Missing X-Webhook-Signature header.")

    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    provided = signature_header.strip()
    if provided.startswith("sha256="):
        provided = provided[len("sha256=") :]
    if not hmac.compare_digest(expected, provided):
        raise AuthenticationFailed("Invalid payment webhook signature.")


@transaction.atomic
def process_payment_callback(
    *,
    raw_body: bytes,
    signature_header: str | None,
    payload: dict,
    request=None,
) -> tuple[Payment, bool]:
    verify_webhook_signature(raw_body=raw_body, signature_header=signature_header)
    reject_pci_fields(payload)

    payment, duplicate = collect_payment(
        patient_id=payload["patient"],
        payment_method_id=payload["payment_method"],
        amount=payload["amount"],
        idempotency_key=payload["idempotency_key"],
        hospital_id=payload.get("hospital"),
        external_reference=payload.get("external_reference", ""),
        notes=payload.get("notes", "Provider callback"),
        allocations=payload.get("allocations", []),
        actor=None,
        request=request,
    )
    if not duplicate:
        record_audit_event(
            action="billing.callback_processed",
            resource_type="payment",
            resource_id=str(payment.id),
            actor=None,
            request=request,
            changed_fields={"idempotency_key": payment.idempotency_key},
        )
    return payment, duplicate


def _refundable_amount(payment: Payment) -> Decimal:
    committed = (
        payment.refunds.filter(status__in=("requested", "approved", "processed")).aggregate(total=Sum("amount"))[
            "total"
        ]
        or Decimal("0.00")
    )
    return max(Decimal("0.00"), _q(payment.amount - _q(committed)))


@transaction.atomic
def request_refund(
    *,
    payment_id: uuid.UUID,
    amount: Decimal,
    reason: str,
    invoice_id: uuid.UUID | None = None,
    actor,
    request=None,
) -> Refund:
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise ValidationError({"reason": "Refund reason is required."})

    resolved_amount = _q(Decimal(str(amount)))
    if resolved_amount <= Decimal("0.00"):
        raise ValidationError({"amount": "Refund amount must be greater than zero."})

    payment = Payment.objects.select_for_update().filter(id=payment_id).first()
    if payment is None:
        raise NotFound("Payment not found.")
    if payment.status not in ("completed", "partially_refunded"):
        raise ConflictError(f"Cannot request refund for payment in status '{payment.status}'.")

    available = _refundable_amount(payment)
    if resolved_amount > available:
        raise ValidationError({"amount": f"Refund ({resolved_amount}) exceeds refundable balance ({available})."})

    invoice = None
    if invoice_id is not None:
        invoice = Invoice.objects.filter(id=invoice_id, patient_id=payment.patient_id).first()
        if invoice is None:
            raise ValidationError({"invoice": "Referenced invoice not found for this patient."})

    refund = Refund.objects.create(
        payment=payment,
        invoice=invoice,
        refund_number=_generate_refund_number(),
        amount=resolved_amount,
        reason=clean_reason,
        status="requested",
        requested_by=actor,
        created_by=actor,
        updated_by=actor,
    )

    record_audit_event(
        action="billing.refund_requested",
        resource_type="refund",
        resource_id=str(refund.id),
        actor=actor,
        request=request,
        changed_fields={"payment_id": str(payment.id), "amount": str(resolved_amount)},
    )
    return refund


@transaction.atomic
def approve_refund(*, refund_id: uuid.UUID, actor, request=None) -> Refund:
    refund = Refund.objects.select_for_update().select_related("payment").filter(id=refund_id).first()
    if refund is None:
        raise NotFound("Refund not found.")
    if refund.status != "requested":
        raise ConflictError(f"Cannot approve refund in status '{refund.status}'.")

    payment = Payment.objects.select_for_update().get(id=refund.payment_id)
    now = timezone.now()
    refund.status = "processed"
    refund.approved_by = actor
    refund.approved_at = now
    refund.processed_at = now
    refund.updated_by = actor
    refund.version += 1
    refund.save()

    total_refunded = payment.refunded_amount
    payment.status = "refunded" if total_refunded >= payment.amount else "partially_refunded"
    payment.updated_by = actor
    payment.version += 1
    payment.save(update_fields=["status", "updated_by", "version", "updated_at"])

    record_audit_event(
        action="billing.refund_approved",
        resource_type="refund",
        resource_id=str(refund.id),
        actor=actor,
        request=request,
        changed_fields={"payment_id": str(payment.id), "amount": str(refund.amount)},
    )
    return refund


@transaction.atomic
def reject_refund(*, refund_id: uuid.UUID, reason: str, actor, request=None) -> Refund:
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise ValidationError({"reason": "Rejection reason is required."})

    refund = Refund.objects.select_for_update().filter(id=refund_id).first()
    if refund is None:
        raise NotFound("Refund not found.")
    if refund.status != "requested":
        raise ConflictError(f"Cannot reject refund in status '{refund.status}'.")

    refund.status = "rejected"
    refund.rejection_reason = clean_reason
    refund.approved_by = actor
    refund.approved_at = timezone.now()
    refund.updated_by = actor
    refund.version += 1
    refund.save()

    record_audit_event(
        action="billing.refund_rejected",
        resource_type="refund",
        resource_id=str(refund.id),
        actor=actor,
        request=request,
        changed_fields={"reason": clean_reason},
    )
    return refund


def get_patient_balance_summary(*, patient_id: uuid.UUID) -> dict:
    patient = Patient.objects.filter(id=patient_id).first()
    if patient is None:
        raise NotFound("Patient not found.")

    posted_invoices = list(
        Invoice.objects.filter(patient=patient, status="posted")
        .prefetch_related("payment_allocations")
        .order_by("-posted_at")
    )

    invoice_rows = []
    total_billed = Decimal("0.00")
    total_allocated = Decimal("0.00")

    for inv in posted_invoices:
        net = inv.net_total
        paid = _invoice_allocated_total(inv)
        balance_due = max(Decimal("0.00"), _q(net - paid))
        total_billed += net
        total_allocated += paid
        invoice_rows.append(
            {
                "id": str(inv.id),
                "invoice_number": inv.invoice_number,
                "source_type": inv.source_type,
                "currency": inv.currency,
                "net_total": f"{net:.2f}",
                "paid_amount": f"{paid:.2f}",
                "balance_due": f"{balance_due:.2f}",
                "posted_at": inv.posted_at.isoformat() if inv.posted_at else None,
            }
        )

    payments = list(
        Payment.objects.filter(patient=patient, status__in=("completed", "partially_refunded", "refunded"))
        .prefetch_related("allocations", "refunds")
    )
    unallocated_credit = Decimal("0.00")
    total_collected = Decimal("0.00")
    total_refunded = Decimal("0.00")
    for p in payments:
        total_collected += p.amount
        total_refunded += p.refunded_amount
        unallocated_credit += p.unallocated_amount

    outstanding = max(Decimal("0.00"), _q(total_billed - total_allocated))
    return {
        "patient_id": str(patient.id),
        "patient_name": patient.legal_name,
        "patient_mrn": patient.mrn,
        "currency": posted_invoices[0].currency if posted_invoices else "INR",
        "total_billed": f"{_q(total_billed):.2f}",
        "total_allocated": f"{_q(total_allocated):.2f}",
        "total_collected": f"{_q(total_collected):.2f}",
        "total_refunded": f"{_q(total_refunded):.2f}",
        "unallocated_credit": f"{_q(unallocated_credit):.2f}",
        "outstanding_balance": f"{outstanding:.2f}",
        "open_invoices": [row for row in invoice_rows if Decimal(row["balance_due"]) > Decimal("0.00")],
        "invoices": invoice_rows,
    }


def get_daily_collection_summary(*, summary_date: date | None = None) -> dict:
    target_date = summary_date or timezone.localdate()
    payments_qs = Payment.objects.filter(
        received_at__date=target_date,
        status__in=("completed", "partially_refunded", "refunded"),
    )

    by_method_raw = (
        payments_qs.values("payment_method__id", "payment_method__code", "payment_method__name")
        .annotate(total_amount=Sum("amount"), payment_count=Count("id"))
        .order_by("payment_method__name")
    )

    by_method = [
        {
            "payment_method_id": str(row["payment_method__id"]),
            "code": row["payment_method__code"],
            "name": row["payment_method__name"],
            "payment_count": row["payment_count"],
            "total_amount": f"{_q(row['total_amount'] or Decimal('0.00')):.2f}",
        }
        for row in by_method_raw
    ]

    gross_collected = _q(payments_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00"))
    refunds_processed = _q(
        Refund.objects.filter(processed_at__date=target_date, status="processed").aggregate(total=Sum("amount"))[
            "total"
        ]
        or Decimal("0.00")
    )
    net_collected = _q(gross_collected - refunds_processed)

    return {
        "date": target_date.isoformat(),
        "payment_count": payments_qs.count(),
        "gross_collected": f"{gross_collected:.2f}",
        "refunds_processed": f"{refunds_processed:.2f}",
        "net_collected": f"{net_collected:.2f}",
        "by_method": by_method,
    }
