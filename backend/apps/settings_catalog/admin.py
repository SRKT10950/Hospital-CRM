from django.contrib import admin

from apps.settings_catalog.models import (
    Bed,
    ConfigurableStatus,
    Department,
    DoctorProfile,
    HospitalProfile,
    InvoiceSequence,
    PaymentMethod,
    ServiceCatalog,
    TaxCode,
    Ward,
)

for model in (
    HospitalProfile,
    Department,
    DoctorProfile,
    TaxCode,
    ServiceCatalog,
    Ward,
    Bed,
    PaymentMethod,
    InvoiceSequence,
    ConfigurableStatus,
):
    admin.site.register(model)
