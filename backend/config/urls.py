"""Root URL configuration for Healthcare CRM."""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "api/v1/",
        include(
            [
                path("", include("apps.core.urls")),
                path("auth/", include("apps.accounts.urls")),
                path("patients/", include("apps.patients.urls")),
                path("patients/", include("apps.patient_record.urls")),
                path("settings/", include("apps.settings_catalog.urls")),
                path("reception/", include("apps.reception.urls")),
                path("opd/", include("apps.opd.urls")),
                path("doctor/", include("apps.doctor_portal.urls")),
                path("invoices/", include("apps.invoices.urls")),
                path("billing/", include("apps.billing.urls")),
                path("ipd/", include("apps.ipd.urls")),
                path("discharges/", include("apps.discharge.urls")),
            ]
        ),
    ),
]
