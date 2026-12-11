from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.opd.views import OPDEncounterViewSet, OPDQueueView

router = DefaultRouter()
router.register("encounters", OPDEncounterViewSet, basename="opd-encounter")

urlpatterns = [
    path("queue/", OPDQueueView.as_view(), name="opd-queue"),
    *router.urls,
]
