from django.contrib import admin

from apps.discharge.models import Discharge, DischargeAmendment


@admin.register(Discharge)
class DischargeAdmin(admin.ModelAdmin):
    list_display = ("admission", "status", "clinical_cleared", "financial_cleared", "discharged_at")
    list_filter = ("status", "clinical_cleared", "financial_cleared")


@admin.register(DischargeAmendment)
class DischargeAmendmentAdmin(admin.ModelAdmin):
    list_display = ("discharge", "version_number", "author", "authored_at")
