from django.contrib import admin

from apps.doctor_portal.models import DoctorDelegation


@admin.register(DoctorDelegation)
class DoctorDelegationAdmin(admin.ModelAdmin):
    list_display = ("delegating_doctor", "delegate_doctor", "starts_at", "ends_at", "is_active")
    list_filter = ("is_active",)
