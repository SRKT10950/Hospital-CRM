from django.contrib import admin

from apps.reception.models import Appointment, Visit


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("patient", "department", "doctor", "scheduled_at", "status", "source")
    list_filter = ("status", "department", "source")
    search_fields = ("patient__mrn", "patient__legal_name")


@admin.register(Visit)
class VisitAdmin(admin.ModelAdmin):
    list_display = ("visit_number", "token_number", "patient", "department", "assigned_doctor", "visit_date", "status")
    list_filter = ("status", "visit_date", "department")
    search_fields = ("visit_number", "patient__mrn", "patient__legal_name")
