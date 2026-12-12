"""Invoice models: Invoice, InvoiceLine, InvoiceAdjustment."""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import BaseModel
from apps.opd.models import OPDEncounter
from apps.patients.models import Patient
from apps.reception.models import Appointment, Visit
from apps.settings_catalog.models import DoctorProfile, HospitalProfile, ServiceCatalog, TaxCode


class Invoice(BaseModel):
    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("posted", "Posted"),
        ("voided", "Voided"),
    ]
    SOURCE_TYPE_CHOICES = [
        ("direct", "Direct / Counter"),
        ("opd", "OPD Visit"),
        ("ipd", "IPD Admission"),
    ]

    hospital = models.ForeignKey(HospitalProfile, on_delete=models.PROTECT, related_name="invoices")
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="invoices")
    visit = models.ForeignKey(
        Visit,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="invoices",
    )
    encounter = models.OneToOneField(
        OPDEncounter,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="auto_invoice",
    )
    appointment = models.ForeignKey(
        Appointment,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="invoices",
    )
    doctor = models.ForeignKey(
        DoctorProfile,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="invoices",
    )
    admission_id = models.UUIDField(null=True, blank=True, db_index=True)
    source_type = models.CharField(max_length=20, choices=SOURCE_TYPE_CHOICES, default="direct", db_index=True)
    invoice_number = models.CharField(max_length=64, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft", db_index=True)
    currency = models.CharField(max_length=10, default="INR")
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    invoice_discount_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    discount_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    tax_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    grand_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    adjustment_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    notes = models.TextField(blank=True)
    policy_snapshot = models.JSONField(default=dict, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    posted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="posted_invoices",
    )
    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="voided_invoices",
    )
    void_reason = models.TextField(blank=True)
    post_idempotency_key = models.CharField(max_length=128, null=True, blank=True, unique=True)

    class Meta:
        db_table = "invoice"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["hospital", "invoice_number"],
                condition=Q(invoice_number__isnull=False),
                name="uq_invoice_hospital_number",
            ),
        ]
        indexes = [
            models.Index(fields=["patient", "-created_at"], name="idx_invoice_patient_created"),
            models.Index(fields=["status", "-created_at"], name="idx_invoice_status_created"),
        ]

    @property
    def net_total(self) -> Decimal:
        return (self.grand_total + self.adjustment_total).quantize(Decimal("0.01"))

    def __str__(self) -> str:
        label = self.invoice_number or f"DRAFT-{str(self.id)[:8]}"
        return f"{label} ({self.status})"


class InvoiceLine(BaseModel):
    LINE_TYPE_CHOICES = [
        ("consultation", "Consultation"),
        ("revisit_waiver", "Revisit Waiver"),
        ("service", "Service / Charge"),
    ]

    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="lines")
    line_type = models.CharField(max_length=20, choices=LINE_TYPE_CHOICES, default="service")
    service_catalog = models.ForeignKey(
        ServiceCatalog,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="invoice_lines",
    )
    description_snapshot = models.CharField(max_length=255)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1.00"))
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    tax_code = models.ForeignKey(
        TaxCode,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="invoice_lines",
    )
    tax_rate_snapshot = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    line_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "invoice_line"
        ordering = ["sort_order", "created_at"]

    def __str__(self) -> str:
        return f"{self.description_snapshot} x {self.quantity} = {self.line_total}"


class InvoiceAdjustment(BaseModel):
    TYPE_CHOICES = [
        ("credit_note", "Credit Note"),
        ("debit_note", "Debit Note"),
    ]
    STATUS_CHOICES = [
        ("posted", "Posted"),
    ]

    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="adjustments")
    adjustment_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    adjustment_number = models.CharField(max_length=64, unique=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="posted")
    issued_at = models.DateTimeField(default=timezone.now)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="issued_invoice_adjustments",
    )

    class Meta:
        db_table = "invoice_adjustment"
        ordering = ["-issued_at"]

    def __str__(self) -> str:
        return f"{self.adjustment_number} ({self.adjustment_type}: {self.amount})"
