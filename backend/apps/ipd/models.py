"""IPD models: IPDAdmission, BedAssignment, IPDTransfer, IPDDailyCharge."""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import BaseModel
from apps.patients.models import Patient
from apps.reception.models import Visit
from apps.settings_catalog.models import Bed, DoctorProfile, HospitalProfile, ServiceCatalog


class IPDAdmission(BaseModel):
    STATUS_CHOICES = [
        ("requested", "Requested"),
        ("admitted", "Admitted"),
        ("discharge_ready", "Discharge Ready"),
        ("discharged", "Discharged"),
        ("cancelled", "Cancelled"),
    ]
    SOURCE_CHOICES = [
        ("direct", "Direct Admission"),
        ("opd", "OPD Referral"),
        ("emergency", "Emergency"),
    ]

    hospital = models.ForeignKey(HospitalProfile, on_delete=models.PROTECT, related_name="ipd_admissions")
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="ipd_admissions")
    admission_number = models.CharField(max_length=64, unique=True)
    admitting_doctor = models.ForeignKey(
        DoctorProfile,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="ipd_admissions",
    )
    source_visit = models.ForeignKey(
        Visit,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="ipd_admissions",
    )
    admission_source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default="direct")
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default="requested", db_index=True)
    current_bed = models.ForeignKey(
        Bed,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="current_admissions",
    )
    admitted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    discharge_ready_at = models.DateTimeField(null=True, blank=True)
    discharged_at = models.DateTimeField(null=True, blank=True)
    reason_for_admission = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "ipd_admission"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["patient", "-admitted_at"], name="idx_ipd_patient_admitted"),
        ]

    def __str__(self) -> str:
        return f"{self.admission_number} ({self.status})"


class BedAssignment(BaseModel):
    admission = models.ForeignKey(IPDAdmission, on_delete=models.PROTECT, related_name="bed_assignments")
    bed = models.ForeignKey(Bed, on_delete=models.PROTECT, related_name="assignments")
    start_at = models.DateTimeField(default=timezone.now)
    end_at = models.DateTimeField(null=True, blank=True)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="bed_assignments",
    )

    class Meta:
        db_table = "bed_assignment"
        ordering = ["-start_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["bed"],
                condition=Q(end_at__isnull=True),
                name="uq_bed_active_assignment",
            ),
            models.UniqueConstraint(
                fields=["admission"],
                condition=Q(end_at__isnull=True),
                name="uq_admission_active_bed",
            ),
        ]
        indexes = [
            models.Index(fields=["bed", "start_at", "end_at"], name="idx_bed_assignment_window"),
        ]

    def __str__(self) -> str:
        return f"{self.admission.admission_number} -> {self.bed}"


class IPDTransfer(BaseModel):
    admission = models.ForeignKey(IPDAdmission, on_delete=models.PROTECT, related_name="transfers")
    from_bed = models.ForeignKey(Bed, on_delete=models.PROTECT, related_name="transfers_from")
    to_bed = models.ForeignKey(Bed, on_delete=models.PROTECT, related_name="transfers_to")
    transferred_at = models.DateTimeField(default=timezone.now)
    reason = models.TextField()
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ipd_transfers",
    )

    class Meta:
        db_table = "ipd_transfer"
        ordering = ["-transferred_at"]

    def __str__(self) -> str:
        return f"{self.admission.admission_number}: {self.from_bed} -> {self.to_bed}"


class IPDDailyCharge(BaseModel):
    STATUS_CHOICES = [
        ("captured", "Captured"),
        ("billed", "Billed"),
        ("voided", "Voided"),
    ]

    admission = models.ForeignKey(IPDAdmission, on_delete=models.PROTECT, related_name="daily_charges")
    service_catalog = models.ForeignKey(ServiceCatalog, on_delete=models.PROTECT, related_name="ipd_daily_charges")
    service_date = models.DateField(default=timezone.localdate, db_index=True)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1.00"))
    unit_price_snapshot = models.DecimalField(max_digits=12, decimal_places=2)
    line_total = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="captured", db_index=True)
    notes = models.TextField(blank=True)
    captured_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="captured_ipd_charges",
    )

    class Meta:
        db_table = "ipd_daily_charge"
        ordering = ["-service_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.admission.admission_number} - {self.service_catalog.name} ({self.service_date})"
