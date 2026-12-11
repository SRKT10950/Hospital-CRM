from django.contrib import admin

from apps.invoices.models import Invoice, InvoiceAdjustment, InvoiceLine


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("invoice_number", "patient", "source_type", "status", "grand_total", "posted_at")
    list_filter = ("status", "source_type", "hospital")
    search_fields = ("invoice_number", "patient__mrn", "patient__legal_name")


@admin.register(InvoiceLine)
class InvoiceLineAdmin(admin.ModelAdmin):
    list_display = ("invoice", "description_snapshot", "quantity", "unit_price", "line_total")


@admin.register(InvoiceAdjustment)
class InvoiceAdjustmentAdmin(admin.ModelAdmin):
    list_display = ("adjustment_number", "invoice", "adjustment_type", "amount", "issued_at")
    list_filter = ("adjustment_type",)
