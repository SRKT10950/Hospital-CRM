from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.billing.views import (
    DailyCollectionSummaryView,
    PatientBalanceView,
    PaymentViewSet,
    RefundViewSet,
)

router = DefaultRouter()
router.register("payments", PaymentViewSet, basename="billing-payment")
router.register("refunds", RefundViewSet, basename="billing-refund")

urlpatterns = [
    path("patients/<uuid:patient_id>/balance/", PatientBalanceView.as_view(), name="billing-patient-balance"),
    path("daily-summary/", DailyCollectionSummaryView.as_view(), name="billing-daily-summary"),
    *router.urls,
]
