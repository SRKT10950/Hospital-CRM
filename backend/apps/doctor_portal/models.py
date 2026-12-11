"""Doctor Portal models: explicit time-bounded doctor delegation."""
from django.db import models

from apps.core.models import BaseModel
from apps.settings_catalog.models import DoctorProfile


class DoctorDelegation(BaseModel):
    """Explicit time-bounded delegation allowing a covering doctor to access assigned queue/patients."""

    delegating_doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.PROTECT,
        related_name="delegations_granted",
    )
    delegate_doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.PROTECT,
        related_name="delegations_received",
    )
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    reason = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "doctor_delegation"
        ordering = ["-starts_at"]

    def __str__(self) -> str:
        return f"{self.delegating_doctor.staff_code} -> {self.delegate_doctor.staff_code}"
