"""OPD models: OPDEncounter, ClinicalObservation, ClinicalNoteVersion."""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import BaseModel
from apps.patients.models import Patient
from apps.reception.models import Visit
from apps.settings_catalog.models import DoctorProfile


class OPDEncounter(BaseModel):
    STATUS_CHOICES = [
        ("in_progress", "In Progress"),
        ("referred_to_ipd", "Referred to IPD"),
        ("finalized", "Finalized"),
    ]

    visit = models.OneToOneField(Visit, on_delete=models.PROTECT, related_name="opd_encounter")
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="opd_encounters")
    doctor = models.ForeignKey(
        DoctorProfile,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="opd_encounters",
    )
    chief_complaint = models.TextField(blank=True)
    clinical_notes = models.TextField(blank=True)
    diagnosis_summary = models.TextField(blank=True)
    follow_up_at = models.DateTimeField(null=True, blank=True)
    follow_up_plan = models.TextField(blank=True)
    allergies_snapshot = models.TextField(blank=True)
    orders_notes = models.TextField(blank=True)
    original_consultation_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    revisit_waiver_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    effective_consultation_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    is_free_revisit = models.BooleanField(default=False)
    revisit_policy_version = models.PositiveIntegerField(default=1)
    anchor_encounter = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="free_revisits",
    )
    fee_override_reason = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default="in_progress", db_index=True)
    finalized_at = models.DateTimeField(null=True, blank=True)
    finalized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="finalized_encounters",
    )

    class Meta:
        db_table = "opd_encounter"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Encounter {self.visit.visit_number} ({self.status})"


class ClinicalObservation(BaseModel):
    CODE_CHOICES = [
        ("bp_systolic", "BP Systolic"),
        ("bp_diastolic", "BP Diastolic"),
        ("heart_rate", "Heart Rate"),
        ("temperature_c", "Temperature (C)"),
        ("spo2", "SpO2"),
        ("respiratory_rate", "Respiratory Rate"),
        ("weight_kg", "Weight (kg)"),
        ("height_cm", "Height (cm)"),
    ]

    encounter = models.ForeignKey(OPDEncounter, on_delete=models.PROTECT, related_name="observations")
    code = models.CharField(max_length=40, choices=CODE_CHOICES)
    value = models.DecimalField(max_digits=8, decimal_places=2)
    unit = models.CharField(max_length=20)
    observed_at = models.DateTimeField(default=timezone.now)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_observations",
    )

    class Meta:
        db_table = "clinical_observation"
        ordering = ["-observed_at"]

    def __str__(self) -> str:
        return f"{self.code}={self.value} {self.unit}"


class ClinicalNoteVersion(BaseModel):
    encounter = models.ForeignKey(OPDEncounter, on_delete=models.PROTECT, related_name="note_versions")
    version_number = models.PositiveIntegerField()
    content = models.TextField()
    diagnosis_summary = models.TextField(blank=True)
    is_amendment = models.BooleanField(default=False)
    amendment_reason = models.TextField(blank=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="authored_note_versions",
    )
    is_finalized = models.BooleanField(default=True)

    class Meta:
        db_table = "clinical_note_version"
        ordering = ["-version_number"]
        constraints = [
            models.UniqueConstraint(fields=["encounter", "version_number"], name="uq_opd_note_version"),
        ]

    def __str__(self) -> str:
        return f"{self.encounter_id} v{self.version_number}"
