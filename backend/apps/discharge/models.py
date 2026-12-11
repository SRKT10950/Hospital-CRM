"""Discharge models: Discharge and DischargeAmendment."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import BaseModel
from apps.ipd.models import IPDAdmission


class Discharge(BaseModel):
    STATUS_CHOICES = [
        ("planned", "Planned"),
        ("ready", "Ready for Authorization"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]

    admission = models.OneToOneField(IPDAdmission, on_delete=models.PROTECT, related_name="discharge")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="planned", db_index=True)
    planned_at = models.DateTimeField(null=True, blank=True)
    discharged_at = models.DateTimeField(null=True, blank=True, db_index=True)
    summary = models.TextField(blank=True)
    instructions = models.TextField(blank=True)
    follow_up_plan = models.TextField(blank=True)

    # Distinct clinical vs financial clearances & policy
    clinical_cleared = models.BooleanField(default=False)
    financial_cleared = models.BooleanField(default=False)
    pharmacy_cleared = models.BooleanField(default=False)
    require_financial_clearance = models.BooleanField(default=True)

    authorized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="authorized_discharges",
    )
    authorized_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "discharge"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Discharge {self.admission.admission_number} ({self.status})"


class DischargeAmendment(BaseModel):
    discharge = models.ForeignKey(Discharge, on_delete=models.PROTECT, related_name="amendments")
    version_number = models.PositiveIntegerField()
    summary = models.TextField()
    instructions = models.TextField()
    follow_up_plan = models.TextField(blank=True)
    reason = models.TextField()
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="discharge_amendments",
    )
    authored_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "discharge_amendment"
        ordering = ["-version_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["discharge", "version_number"],
                name="uq_discharge_amendment_version",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.discharge.admission.admission_number} v{self.version_number}"
