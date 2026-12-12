"""Reception models: Appointment and Visit."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import BaseModel
from apps.patients.models import Patient
from apps.settings_catalog.models import Department, DoctorProfile


class Appointment(BaseModel):
    STATUS_CHOICES = [
        ("scheduled", "Scheduled"),
        ("checked_in", "Checked In"),
        ("cancelled", "Cancelled"),
        ("no_show", "No Show"),
        ("completed", "Completed"),
    ]
    SOURCE_CHOICES = [
        ("walk_in", "Walk-In"),
        ("phone", "Phone"),
        ("online", "Online"),
        ("referral", "Referral"),
    ]

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="appointments")
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="appointments")
    doctor = models.ForeignKey(
        DoctorProfile,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="appointments",
    )
    scheduled_at = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default="scheduled", db_index=True)
    source = models.CharField(max_length=30, choices=SOURCE_CHOICES, default="walk_in")
    notes = models.TextField(blank=True)
    cancellation_reason = models.TextField(blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "appointment"
        ordering = ["scheduled_at"]
        indexes = [
            models.Index(fields=["doctor", "scheduled_at", "status"], name="idx_appt_doc_sched_status"),
        ]

    def __str__(self) -> str:
        return f"{self.patient.mrn} @ {self.scheduled_at.isoformat()} ({self.status})"


class Visit(BaseModel):
    VISIT_TYPE_CHOICES = [
        ("opd", "OPD"),
        ("follow_up", "Follow-Up"),
        ("emergency", "Emergency"),
    ]
    STATUS_CHOICES = [
        ("checked_in", "Checked In"),
        ("in_consultation", "In Consultation"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="visits")
    appointment = models.OneToOneField(
        Appointment,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="visit",
    )
    visit_number = models.CharField(max_length=64, unique=True)
    visit_date = models.DateField(default=timezone.localdate, db_index=True)
    visit_type = models.CharField(max_length=30, choices=VISIT_TYPE_CHOICES, default="opd")
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default="checked_in", db_index=True)
    token_number = models.PositiveIntegerField()
    check_in_at = models.DateTimeField(default=timezone.now)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="visits")
    assigned_doctor = models.ForeignKey(
        DoctorProfile,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="visits",
    )
    cancellation_reason = models.TextField(blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "visit"
        ordering = ["visit_date", "token_number"]
        indexes = [
            models.Index(fields=["patient", "-visit_date"], name="idx_visit_patient_date"),
            models.Index(fields=["visit_date", "department", "status"], name="idx_visit_queue_filter"),
        ]

    def __str__(self) -> str:
        return f"{self.visit_number} (Token #{self.token_number})"


class PublicAppointmentRequest(BaseModel):
    """Unverified new-patient booking request, reviewed by Reception before creating records."""

    STATUS_CHOICES = [
        ("pending", "Pending Review"),
        ("confirmed", "Confirmed"),
        ("declined", "Declined"),
    ]

    legal_name = models.CharField(max_length=200)
    phone = models.CharField(max_length=32, db_index=True)
    email = models.EmailField(blank=True)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="public_appointment_requests")
    doctor = models.ForeignKey(
        DoctorProfile,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="public_appointment_requests",
    )
    scheduled_at = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending", db_index=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_public_appointment_requests",
    )
    appointment = models.OneToOneField(
        Appointment,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="public_request",
    )

    class Meta:
        db_table = "public_appointment_request"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"New patient request {self.id} ({self.status})"
