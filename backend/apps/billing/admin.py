from django.contrib import admin

from apps.billing.models import Payment, PaymentAllocation, Receipt, Refund


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "payment_method", "amount", "currency", "status", "received_at")
    list_filter = ("status", "payment_method")
    search_fields = ("patient__mrn", "patient__legal_name", "external_reference", "idempotency_key")


@admin.register(PaymentAllocation)
class PaymentAllocationAdmin(admin.ModelAdmin):
    list_display = ("payment", "invoice", "amount", "allocated_at")


@admin.register(Receipt)
class ReceiptAdmin(admin.ModelAdmin):
    list_display = ("receipt_number", "payment", "issued_at")


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    list_display = ("refund_number", "payment", "amount", "status", "requested_at")
    list_filter = ("status",)
