from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.ipd.views import IPDAdmissionViewSet, WardBedAvailabilityView

router = DefaultRouter()
router.register("admissions", IPDAdmissionViewSet, basename="ipd-admission")

urlpatterns = [
    path("beds/availability/", WardBedAvailabilityView.as_view(), name="ipd-bed-availability"),
    *router.urls,
]
