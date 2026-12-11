"""API views for Patient Master."""
import uuid
from datetime import date

from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.core.audit import record_audit_event
from apps.core.permissions import HasCRMPermission
from apps.patients.models import DEFAULT_HOSPITAL_ID, Patient
from apps.patients.serializers import (
    PatientDetailSerializer,
    PatientListSerializer,
    PatientMergeEventSerializer,
    PatientMergeRequestSerializer,
    PatientWriteSerializer,
)
from apps.patients.services import (
    create_patient,
    deactivate_patient,
    deactivate_stale_patients,
    find_duplicate_candidates,
    merge_patients,
    update_patient,
)


class PatientViewSet(viewsets.ModelViewSet):
    """Patient Master CRUD, search, duplicate review, and merge workflow."""

    permission_classes = [HasCRMPermission]
    permission_map = {
        "list": "patients.view",
        "retrieve": "patients.view",
        "duplicates": "patients.view",
        "patient_duplicates": "patients.view",
        "create": "patients.create",
        "update": "patients.update",
        "partial_update": "patients.update",
        "deactivate": "patients.update",
        "deactivate_stale": "patients.update",
        "merge": "patients.merge",
    }

    def get_queryset(self):
        qs = Patient.objects.all()
        if self.action == "retrieve":
            qs = qs.prefetch_related("identifiers", "contacts")

        if self.action != "list":
            return qs

        params = self.request.query_params
        search = (params.get("search") or "").strip()
        mrn = (params.get("mrn") or "").strip()
        name = (params.get("name") or "").strip()
        phone = (params.get("phone") or "").strip()
        is_active = params.get("is_active")

        if search:
            qs = qs.filter(
                Q(mrn__icontains=search)
                | Q(legal_name__icontains=search)
                | Q(preferred_name__icontains=search)
                | Q(phone__icontains=search)
            )
        if mrn:
            qs = qs.filter(mrn__icontains=mrn)
        if name:
            qs = qs.filter(Q(legal_name__icontains=name) | Q(preferred_name__icontains=name))
        if phone:
            qs = qs.filter(phone__icontains=phone)
        if is_active in ("true", "false"):
            qs = qs.filter(is_active=(is_active == "true"))

        return qs.order_by("legal_name", "mrn")

    def get_serializer_class(self):
        if self.action == "list":
            return PatientListSerializer
        if self.action in ("create", "update", "partial_update"):
            return PatientWriteSerializer
        return PatientDetailSerializer

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        record_audit_event(
            action="patient.viewed",
            resource_type="patient",
            resource_id=str(instance.id),
            actor=request.user,
            request=request,
        )
        serializer = PatientDetailSerializer(instance)
        return Response(serializer.data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        patient = create_patient(
            validated_data=serializer.validated_data,
            actor=request.user,
            request=request,
        )
        return Response(PatientDetailSerializer(patient).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        patient = update_patient(
            patient=instance,
            validated_data=serializer.validated_data,
            actor=request.user,
            request=request,
        )
        return Response(PatientDetailSerializer(patient).data, status=status.HTTP_200_OK)

    def destroy(self, request, *args, **kwargs):
        return Response(
            {"error": {"code": "method_not_allowed", "message": "Use deactivate endpoint instead of DELETE."}},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        patient = self.get_object()
        updated = deactivate_patient(patient=patient, actor=request.user, request=request)
        return Response(PatientDetailSerializer(updated).data, status=status.HTTP_200_OK)

    @action(detail=False, methods=["post"], url_path="deactivate-stale")
    def deactivate_stale(self, request):
        count = deactivate_stale_patients(actor=request.user, request=request)
        return Response({"deactivated_count": count}, status=status.HTTP_200_OK)

    @action(detail=False, methods=["get"])
    def duplicates(self, request):
        params = request.query_params
        dob_raw = (params.get("date_of_birth") or "").strip()
        dob = None
        if dob_raw:
            try:
                dob = date.fromisoformat(dob_raw)
            except ValueError as exc:
                raise ValidationError({"date_of_birth": "Invalid ISO date format (YYYY-MM-DD)."}) from exc

        exclude_raw = (params.get("exclude_id") or "").strip()
        exclude_id = None
        if exclude_raw:
            try:
                exclude_id = uuid.UUID(exclude_raw)
            except ValueError as exc:
                raise ValidationError({"exclude_id": "Invalid UUID."}) from exc

        candidates = find_duplicate_candidates(
            hospital_id=DEFAULT_HOSPITAL_ID,
            legal_name=params.get("legal_name", ""),
            phone=params.get("phone", ""),
            date_of_birth=dob,
            exclude_id=exclude_id,
        )
        payload = [
            {
                "patient": PatientListSerializer(item["patient"]).data,
                "match_reasons": item["match_reasons"],
            }
            for item in candidates
        ]
        return Response({"results": payload}, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="duplicates")
    def patient_duplicates(self, request, pk=None):
        patient = self.get_object()
        candidates = find_duplicate_candidates(
            hospital_id=patient.hospital_id,
            legal_name=patient.legal_name,
            phone=patient.phone,
            date_of_birth=patient.date_of_birth,
            exclude_id=patient.id,
        )
        payload = [
            {
                "patient": PatientListSerializer(item["patient"]).data,
                "match_reasons": item["match_reasons"],
            }
            for item in candidates
        ]
        return Response({"results": payload}, status=status.HTTP_200_OK)

    @action(detail=False, methods=["post"])
    def merge(self, request):
        serializer = PatientMergeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        merge_event = merge_patients(
            source_patient_id=serializer.validated_data["source_patient_id"],
            target_patient_id=serializer.validated_data["target_patient_id"],
            reason=serializer.validated_data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(PatientMergeEventSerializer(merge_event).data, status=status.HTTP_200_OK)
