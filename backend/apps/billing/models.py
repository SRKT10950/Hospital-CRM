"""Billing models: Payment, PaymentAllocation, Receipt, Refund."""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Sum
from django.utils import timezone

from apps.core.models import BaseModel
from apps.invoices.models import Invoice
from apps.patients.models import Patient
from apps.settings_catalog.models import HospitalProfile, PaymentMethod


class Payment(BaseModel):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("completed", "Completed"),
        ("failed", "Failed"),
        ("partially_refunded", "Partially Refunded"),
        ("refunded", "Refunded"),
    ]

    hospital = models.ForeignKey(HospitalProfile, on_delete=models.PROTECT, related_name="payments")
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="payments")
    payment_method = models.ForeignKey(PaymentMethod, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=10, default="INR")
    external_reference = models.CharField(max_length=128, blank=True)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default="completed", db_index=True)
    received_at = models.DateTimeField(default=timezone.now, db_index=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="received_payments",
    )
    idempotency_key = models.CharField(max_length=128, unique=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "payment"
        ordering = ["-received_at"]
        indexes = [
            models.Index(fields=["patient", "-received_at"], name="idx_payment_patient_date"),
            models.Index(fields=["status", "-received_at"], name="idx_payment_status_date"),
        ]

    @property
    def allocated_amount(self) -> Decimal:
        total = self.allocations.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        return total.quantize(Decimal("0.01"))

    @property
    def refunded_amount(self) -> Decimal:
        total = self.refunds.filter(status="processed").aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        return total.quantize(Decimal("0.01"))

    @property
    def unallocated_amount(self) -> Decimal:
        available = self.amount - self.refunded_amount - self.allocated_amount
        return max(Decimal("0.00"), available).quantize(Decimal("0.01"))

    def __str__(self) -> str:
        return f"Payment {self.amount} {self.currency} ({self.status})"


class PaymentAllocation(BaseModel):
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="allocations")
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="payment_allocations")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    allocated_at = models.DateTimeField(default=timezone.now)
    allocated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="payment_allocations",
    )

    class Meta:
        db_table = "payment_allocation"
        ordering = ["allocated_at"]

    def __str__(self) -> str:
        return f"{self.amount} -> {self.invoice.invoice_number or self.invoice_id}"


class Receipt(BaseModel):
    payment = models.OneToOneField(Payment, on_delete=models.PROTECT, related_name="receipt")
    receipt_number = models.CharField(max_length=64, unique=True)
    issued_at = models.DateTimeField(default=timezone.now)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="issued_receipts",
    )

    class Meta:
        db_table = "receipt"
        ordering = ["-issued_at"]

    def __str__(self) -> str:
        return self.receipt_number


class Refund(BaseModel):
    STATUS_CHOICES = [
        ("requested", "Requested"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("processed", "Processed"),
    ]

    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    invoice = models.ForeignKey(
        Invoice,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="refunds",
    )
    refund_number = models.CharField(max_length=64, unique=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="requested", db_index=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="requested_refunds",
    )
    requested_at = models.DateTimeField(default=timezone.now)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="approved_refunds",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)

    class Meta:
        db_table = "refund"
        ordering = ["-requested_at"]

    def __str__(self) -> str:
        return f"{self.refund_number} ({self.status}: {self.amount})"
