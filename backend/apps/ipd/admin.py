from django.contrib import admin

from apps.ipd.models import BedAssignment, IPDAdmission, IPDDailyCharge, IPDTransfer


@admin.register(IPDAdmission)
class IPDAdmissionAdmin(admin.ModelAdmin):
    list_display = ("admission_number", "patient", "status", "current_bed", "admitted_at")
    list_filter = ("status", "admission_source")
    search_fields = ("admission_number", "patient__mrn", "patient__legal_name")


@admin.register(BedAssignment)
class BedAssignmentAdmin(admin.ModelAdmin):
    list_display = ("admission", "bed", "start_at", "end_at")


@admin.register(IPDTransfer)
class IPDTransferAdmin(admin.ModelAdmin):
    list_display = ("admission", "from_bed", "to_bed", "transferred_at")


@admin.register(IPDDailyCharge)
class IPDDailyChargeAdmin(admin.ModelAdmin):
    list_display = ("admission", "service_catalog", "service_date", "quantity", "line_total", "status")
    list_filter = ("status", "service_date")
