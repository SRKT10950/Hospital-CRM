"""Patient Record models: PatientDocument."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import BaseModel
from apps.patients.models import Patient


class PatientDocument(BaseModel):
    TYPE_CHOICES = [
        ("lab_report", "Lab Report"),
        ("imaging", "Imaging / Scan"),
        ("discharge_summary", "Discharge Summary"),
        ("prescription", "Prescription"),
        ("consent", "Consent Form"),
        ("other", "Other"),
    ]
    SENSITIVITY_CHOICES = [
        ("standard", "Standard"),
        ("restricted", "Restricted"),
    ]

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="documents")
    document_type = models.CharField(max_length=40, choices=TYPE_CHOICES, default="other", db_index=True)
    title = models.CharField(max_length=200)
    storage_key = models.CharField(max_length=255, unique=True)
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, default="application/octet-stream")
    size_bytes = models.PositiveIntegerField(default=0)
    sensitivity = models.CharField(max_length=20, choices=SENSITIVITY_CHOICES, default="standard")
    source_opd_encounter_id = models.UUIDField(null=True, blank=True)
    source_admission_id = models.UUIDField(null=True, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_patient_documents",
    )
    uploaded_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "patient_document"
        ordering = ["-uploaded_at"]
        indexes = [
            models.Index(fields=["patient", "-uploaded_at"], name="idx_pat_doc_patient_date"),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.patient.mrn})"
