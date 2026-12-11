from django.contrib import admin

from apps.opd.models import ClinicalNoteVersion, ClinicalObservation, OPDEncounter


@admin.register(OPDEncounter)
class OPDEncounterAdmin(admin.ModelAdmin):
    list_display = ("visit", "patient", "doctor", "status", "finalized_at")
    list_filter = ("status",)
    search_fields = ("visit__visit_number", "patient__mrn", "patient__legal_name")


@admin.register(ClinicalObservation)
class ClinicalObservationAdmin(admin.ModelAdmin):
    list_display = ("encounter", "code", "value", "unit", "observed_at", "recorded_by")
    list_filter = ("code",)


@admin.register(ClinicalNoteVersion)
class ClinicalNoteVersionAdmin(admin.ModelAdmin):
    list_display = ("encounter", "version_number", "is_amendment", "author", "created_at")
    readonly_fields = (
        "id",
        "encounter",
        "version_number",
        "content",
        "diagnosis_summary",
        "is_amendment",
        "amendment_reason",
        "author",
        "is_finalized",
        "created_at",
    )
