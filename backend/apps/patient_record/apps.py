"""Patient Record app configuration."""
from django.apps import AppConfig


class PatientRecordConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.patient_record"
    verbose_name = "Patient Record"
