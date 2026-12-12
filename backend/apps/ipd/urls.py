from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.ipd.views import (
    IPDAdmissionViewSet,
    IPDAdmissionVitalsFhirView,
    IPDAdmissionVitalsView,
    IPDVitalAmendView,
    WardBedAvailabilityView,
)

router = DefaultRouter()
router.register("admissions", IPDAdmissionViewSet, basename="ipd-admission")

urlpatterns = [
    path("beds/availability/", WardBedAvailabilityView.as_view(), name="ipd-bed-availability"),
    path("admissions/<uuid:admission_id>/vitals/", IPDAdmissionVitalsView.as_view(), name="ipd-admission-vitals"),
    path(
        "admissions/<uuid:admission_id>/vitals/fhir/",
        IPDAdmissionVitalsFhirView.as_view(),
        name="ipd-admission-vitals-fhir",
    ),
    path("vitals/<uuid:vital_id>/amend/", IPDVitalAmendView.as_view(), name="ipd-vital-amend"),
    *router.urls,
]
