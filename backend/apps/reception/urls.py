from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.reception.views import (
    AppointmentViewSet,
    CancelVisitView,
    ReceptionQueueSummaryView,
    ReceptionQueueView,
    WalkInCheckInView,
)

router = DefaultRouter()
router.register("appointments", AppointmentViewSet, basename="reception-appointment")

urlpatterns = [
    path("queue/", ReceptionQueueView.as_view(), name="reception-queue"),
    path("queue/summary/", ReceptionQueueSummaryView.as_view(), name="reception-queue-summary"),
    path("visits/check-in/", WalkInCheckInView.as_view(), name="reception-walkin-checkin"),
    path("visits/<uuid:pk>/cancel/", CancelVisitView.as_view(), name="reception-visit-cancel"),
    *router.urls,
]
