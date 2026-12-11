from django.urls import path

from apps.patient_record.views import (
    PatientDocumentDownloadView,
    PatientDocumentListCreateView,
    PatientTimelineView,
)

urlpatterns = [
    path("<uuid:patient_id>/timeline/", PatientTimelineView.as_view(), name="patient-timeline"),
    path("<uuid:patient_id>/documents/", PatientDocumentListCreateView.as_view(), name="patient-documents"),
    path(
        "<uuid:patient_id>/documents/<uuid:document_id>/download/",
        PatientDocumentDownloadView.as_view(),
        name="patient-document-download",
    ),
]
