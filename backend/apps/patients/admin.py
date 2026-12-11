from django.contrib import admin

from apps.patients.models import Patient, PatientContact, PatientIdentifier, PatientMergeEvent


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("mrn", "legal_name", "phone", "date_of_birth", "is_active", "hospital_id")
    list_filter = ("is_active",)
    search_fields = ("mrn", "legal_name", "preferred_name", "phone", "email")


@admin.register(PatientIdentifier)
class PatientIdentifierAdmin(admin.ModelAdmin):
    list_display = ("patient", "identifier_type", "identifier_value", "issuer", "is_active")
    list_filter = ("identifier_type", "is_active")
    search_fields = ("identifier_value", "patient__mrn", "patient__legal_name")


@admin.register(PatientContact)
class PatientContactAdmin(admin.ModelAdmin):
    list_display = ("patient", "name", "contact_type", "relationship", "phone", "is_emergency")
    list_filter = ("contact_type", "is_emergency")


@admin.register(PatientMergeEvent)
class PatientMergeEventAdmin(admin.ModelAdmin):
    list_display = ("source_patient", "target_patient", "approved_by", "merged_at")
    readonly_fields = ("id", "source_patient", "target_patient", "reason", "approved_by", "merged_at", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
