from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.doctor_portal.views import (
    DoctorAppointmentsView,
    DoctorDashboardView,
    DoctorDelegationViewSet,
    DoctorFollowUpsView,
    DoctorPatientSummaryView,
    DoctorQueueView,
)

router = DefaultRouter()
router.register("delegations", DoctorDelegationViewSet, basename="doctor-delegation")

urlpatterns = [
    path("dashboard/", DoctorDashboardView.as_view(), name="doctor-dashboard"),
    path("queue/", DoctorQueueView.as_view(), name="doctor-queue"),
    path("appointments/", DoctorAppointmentsView.as_view(), name="doctor-appointments"),
    path("follow-ups/", DoctorFollowUpsView.as_view(), name="doctor-follow-ups"),
    path("patients/<uuid:patient_id>/summary/", DoctorPatientSummaryView.as_view(), name="doctor-patient-summary"),
    *router.urls,
]
