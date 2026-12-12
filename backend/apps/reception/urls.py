from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.reception.views import (
    AppointmentViewSet,
    CancelVisitView,
    ReceptionQueueSummaryView,
    ReceptionQueueView,
    PublicAppointmentRequestView,
    WalkInCheckInView,
)
from apps.reception.public_views import (
    PublicAppointmentCreateView,
    PublicAppointmentRequestCreateView,
    PublicBookingChallengeView,
    PublicBookingOptionsView,
)

router = DefaultRouter()
router.register("appointments", AppointmentViewSet, basename="reception-appointment")

urlpatterns = [
    path("public-booking/options/", PublicBookingOptionsView.as_view(), name="public-booking-options"),
    path("public-booking/challenge/", PublicBookingChallengeView.as_view(), name="public-booking-challenge"),
    path("public-booking/appointments/", PublicAppointmentCreateView.as_view(), name="public-booking-create"),
    path("public-booking/requests/", PublicAppointmentRequestCreateView.as_view(), name="public-booking-request-create"),
    path("appointment-requests/", PublicAppointmentRequestView.as_view(), name="appointment-request-list"),
    path("appointment-requests/<uuid:pk>/<str:action>/", PublicAppointmentRequestView.as_view(), name="appointment-request-review"),
    path("queue/", ReceptionQueueView.as_view(), name="reception-queue"),
    path("queue/summary/", ReceptionQueueSummaryView.as_view(), name="reception-queue-summary"),
    path("visits/check-in/", WalkInCheckInView.as_view(), name="reception-walkin-checkin"),
    path("visits/<uuid:pk>/cancel/", CancelVisitView.as_view(), name="reception-visit-cancel"),
    *router.urls,
]
