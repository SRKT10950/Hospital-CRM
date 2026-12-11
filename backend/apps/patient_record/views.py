"""API views for Patient Record unified timeline and private documents."""
from datetime import date

from django.http import FileResponse
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import record_audit_event
from apps.core.permissions import HasCRMPermission
from apps.patient_record.models import PatientDocument
from apps.patient_record.serializers import PatientDocumentSerializer, PatientDocumentUploadSerializer
from apps.patient_record.services import (
    _has_any_perm,
    get_patient_timeline,
    open_authorized_document,
    upload_patient_document,
)


def _parse_optional_date(raw: str | None, field: str) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValidationError({field: "Invalid ISO date format (YYYY-MM-DD)."}) from exc


class PatientTimelineView(APIView):
    """Unified, section-filtered, paginated patient chart timeline."""

    permission_classes = [HasCRMPermission]
    required_permission = "patient_record.view"

    def get(self, request, patient_id):
        raw_sections = (request.query_params.get("sections") or "").strip()
        sections = [s.strip() for s in raw_sections.split(",") if s.strip()] if raw_sections else None
        date_from = _parse_optional_date(request.query_params.get("date_from"), "date_from")
        date_to = _parse_optional_date(request.query_params.get("date_to"), "date_to")

        try:
            page = int(request.query_params.get("page", "1"))
            page_size = int(request.query_params.get("page_size", "20"))
        except ValueError as exc:
            raise ValidationError({"page": "Invalid pagination parameter."}) from exc

        purpose = request.query_params.get("purpose", "care_delivery")
        data = get_patient_timeline(
            patient_id=patient_id,
            sections=sections,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
            purpose=purpose,
            actor=request.user,
            request=request,
        )
        return Response(data)


class PatientDocumentListCreateView(generics.ListCreateAPIView):
    """Paginated list & private upload of patient documents."""

    permission_classes = [HasCRMPermission]
    permission_map = {
        "get": ["patient_record.view_documents", "patient_record.view"],
        "post": "patient_record.manage_documents",
    }
    parser_classes = [MultiPartParser, FormParser]
    serializer_class = PatientDocumentSerializer

    def get_queryset(self):
        patient_id = self.kwargs["patient_id"]
        qs = PatientDocument.objects.select_related("uploaded_by").filter(patient_id=patient_id)
        if not _has_any_perm(self.request.user, ("patient_record.view_restricted", "opd.view")):
            qs = qs.filter(sensitivity="standard")
        doc_type = self.request.query_params.get("document_type")
        if doc_type:
            qs = qs.filter(document_type=doc_type)
        return qs.order_by("-uploaded_at")

    def list(self, request, *args, **kwargs):
        record_audit_event(
            action="patient_record.documents_listed",
            resource_type="patient",
            resource_id=str(kwargs["patient_id"]),
            actor=request.user,
            request=request,
        )
        return super().list(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        serializer = PatientDocumentUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        doc = upload_patient_document(
            patient_id=kwargs["patient_id"],
            title=data["title"],
            document_type=data["document_type"],
            sensitivity=data["sensitivity"],
            uploaded_file=data["file"],
            actor=request.user,
            request=request,
        )
        return Response(PatientDocumentSerializer(doc).data, status=status.HTTP_201_CREATED)


class PatientDocumentDownloadView(APIView):
    """Authorized streaming download endpoint for private patient documents."""

    permission_classes = [HasCRMPermission]
    required_permission = ["patient_record.view_documents", "patient_record.view"]

    def get(self, request, patient_id, document_id):
        doc, file_handle = open_authorized_document(
            patient_id=patient_id,
            document_id=document_id,
            actor=request.user,
            request=request,
        )
        return FileResponse(
            file_handle,
            as_attachment=True,
            filename=doc.original_filename,
            content_type=doc.content_type,
        )
