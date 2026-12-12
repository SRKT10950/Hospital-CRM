"""Patient Master models: Patient, PatientIdentifier, PatientContact, PatientMergeEvent."""
import uuid

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils import timezone

from apps.core.models import BaseModel

DEFAULT_HOSPITAL_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")

GENDER_CHOICES = [
    ("male", "Male"),
    ("female", "Female"),
    ("other", "Other"),
    ("prefer_not_to_say", "Prefer not to say"),
]

BLOOD_GROUP_CHOICES = [
    ("A+", "A+"),
    ("A-", "A-"),
    ("B+", "B+"),
    ("B-", "B-"),
    ("AB+", "AB+"),
    ("AB-", "AB-"),
    ("O+", "O+"),
    ("O-", "O-"),
]


class Patient(BaseModel):
    """Hospital-scoped patient master record."""

    hospital_id = models.UUIDField(default=DEFAULT_HOSPITAL_ID, db_index=True)
    mrn = models.CharField(max_length=64, db_index=True)
    legal_name = models.CharField(max_length=200, db_index=True)
    preferred_name = models.CharField(max_length=150, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    age = models.PositiveSmallIntegerField(null=True, blank=True)
    gender = models.CharField(max_length=30, choices=GENDER_CHOICES, blank=True)
    blood_group = models.CharField(max_length=10, choices=BLOOD_GROUP_CHOICES, blank=True)
    sex_at_birth = models.CharField(max_length=20, blank=True)
    phone = models.CharField(max_length=32, blank=True, db_index=True)
    email = models.EmailField(blank=True)
    address_line = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=100, blank=True)
    password_hash = models.CharField(max_length=128, blank=True)
    last_visit_date = models.DateField(null=True, blank=True, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    merged_into = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="merged_sources",
    )

    class Meta:
        db_table = "patient"
        ordering = ["legal_name", "mrn"]
        constraints = [
            models.UniqueConstraint(fields=["hospital_id", "mrn"], name="uq_patient_hospital_mrn"),
        ]
        indexes = [
            models.Index(fields=["hospital_id", "phone"], name="idx_patient_hospital_phone"),
            models.Index(fields=["hospital_id", "legal_name"], name="idx_patient_hospital_name"),
        ]

    @property
    def has_portal_password(self) -> bool:
        return bool(self.password_hash)

    def set_portal_password(self, raw_password: str) -> None:
        self.password_hash = make_password(raw_password) if raw_password else ""

    def check_portal_password(self, raw_password: str) -> bool:
        if not self.password_hash or not raw_password:
            return False
        return check_password(raw_password, self.password_hash)

    def __str__(self) -> str:
        return f"{self.mrn} - {self.legal_name}"


class PatientIdentifier(BaseModel):
    """External or government identifier linked to a patient."""

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="identifiers")
    identifier_type = models.CharField(max_length=50)
    identifier_value = models.CharField(max_length=120)
    issuer = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "patient_identifier"
        constraints = [
            models.UniqueConstraint(
                fields=["identifier_type", "identifier_value", "issuer"],
                name="uq_patient_identifier_type_val_issuer",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.identifier_type}:{self.identifier_value}"


class PatientContact(BaseModel):
    """Patient emergency or next-of-kin contact."""

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="contacts")
    contact_type = models.CharField(max_length=40, default="emergency")
    name = models.CharField(max_length=150)
    relationship = models.CharField(max_length=80, blank=True)
    phone = models.CharField(max_length=32)
    is_emergency = models.BooleanField(default=True)

    class Meta:
        db_table = "patient_contact"
        ordering = ["-is_emergency", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.contact_type})"


class PatientMergeEvent(BaseModel):
    """Immutable audit record of an approved patient merge."""

    source_patient = models.ForeignKey(
        Patient,
        on_delete=models.PROTECT,
        related_name="merge_events_as_source",
    )
    target_patient = models.ForeignKey(
        Patient,
        on_delete=models.PROTECT,
        related_name="merge_events_as_target",
    )
    reason = models.TextField()
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_patient_merges",
    )
    merged_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "patient_merge_event"
        ordering = ["-merged_at"]

    def __str__(self) -> str:
        return f"{self.source_patient.mrn} -> {self.target_patient.mrn}"
