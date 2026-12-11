from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.settings_catalog.views import (
    BedViewSet,
    ConfigurableStatusViewSet,
    DepartmentViewSet,
    DoctorProfileViewSet,
    HospitalProfileViewSet,
    InvoiceSequenceViewSet,
    PaymentMethodViewSet,
    ServiceCatalogViewSet,
    SettingsAuditView,
    TaxCodeViewSet,
    WardViewSet,
)

router = DefaultRouter()
router.register("hospitals", HospitalProfileViewSet, basename="settings-hospital")
router.register("departments", DepartmentViewSet, basename="settings-department")
router.register("doctors", DoctorProfileViewSet, basename="settings-doctor")
router.register("tax-codes", TaxCodeViewSet, basename="settings-tax-code")
router.register("services", ServiceCatalogViewSet, basename="settings-service")
router.register("wards", WardViewSet, basename="settings-ward")
router.register("beds", BedViewSet, basename="settings-bed")
router.register("payment-methods", PaymentMethodViewSet, basename="settings-payment-method")
router.register("invoice-sequences", InvoiceSequenceViewSet, basename="settings-invoice-sequence")
router.register("statuses", ConfigurableStatusViewSet, basename="settings-status")

urlpatterns = [
    path("audit/", SettingsAuditView.as_view(), name="settings-audit"),
    *router.urls,
]
