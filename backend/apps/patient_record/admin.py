from django.contrib import admin

from apps.patient_record.models import PatientDocument


@admin.register(PatientDocument)
class PatientDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "patient", "document_type", "sensitivity", "uploaded_at")
    list_filter = ("document_type", "sensitivity")
