from django.contrib import admin

from apps.core.models import AuditEvent


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "action", "resource_type", "resource_id", "actor", "request_id")
    list_filter = ("action", "resource_type")
    search_fields = ("resource_id", "request_id", "actor__username")
    readonly_fields = (
        "id",
        "actor",
        "action",
        "resource_type",
        "resource_id",
        "timestamp",
        "request_id",
        "ip_address",
        "changed_fields",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
