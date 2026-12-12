"""API views for OPD Encounters."""
from datetime import date

from django.utils import timezone
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.core.audit import record_audit_event
from apps.core.permissions import HasCRMPermission
from apps.opd.models import OPDEncounter
from apps.opd.serializers import (
    ClinicalNoteVersionSerializer,
    ClinicalObservationSerializer,
    OPDEncounterAmendSerializer,
    OPDEncounterCreateSerializer,
    OPDEncounterDetailSerializer,
    OPDEncounterUpdateSerializer,
    OPDFeeOverrideSerializer,
    OPDQueueItemSerializer,
)
from apps.opd.services import (
    amend_finalized_encounter,
    finalize_encounter,
    override_encounter_fee,
    record_observation,
    start_encounter_from_visit,
    update_draft_encounter,
)
from apps.reception.models import Visit


def _parse_date_param(raw: str | None) -> date:
    if not raw:
        return timezone.localdate()
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValidationError({"date": "Invalid ISO date format (YYYY-MM-DD)."}) from exc


class OPDQueueView(generics.ListAPIView):
    """Paginated OPD queue of checked-in / in-consultation / completed visits."""

    permission_classes = [HasCRMPermission]
    required_permission = "opd.view"
    serializer_class = OPDQueueItemSerializer

    def get_queryset(self):
        params = self.request.query_params
        queue_date = _parse_date_param(params.get("date"))
        qs = (
            Visit.objects.select_related("patient", "department", "assigned_doctor", "opd_encounter")
            .filter(visit_date=queue_date)
            .exclude(status="cancelled")
        )
        if params.get("department_id"):
            qs = qs.filter(department_id=params["department_id"])
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        return qs.order_by("token_number")


class OPDEncounterViewSet(viewsets.ModelViewSet):
    """OPD encounter lifecycle, observations, finalization, and amendments."""

    permission_classes = [HasCRMPermission]
    permission_map = {
        "list": "opd.view",
        "retrieve": "opd.view",
        "create": "opd.manage",
        "update": "opd.manage",
        "partial_update": "opd.manage",
        "observations": "opd.manage",
        "finalize": "opd.manage",
        "amend": "opd.manage",
        "fee_override": ["opd.override_fee", "opd.manage_all"],
        "generate_invoice": ["invoices.manage", "opd.manage"],
    }
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = OPDEncounter.objects.select_related(
            "visit",
            "visit__department",
            "patient",
            "doctor",
        ).prefetch_related("observations__recorded_by", "note_versions__author")
        patient_id = self.request.query_params.get("patient_id")
        if patient_id:
            qs = qs.filter(patient_id=patient_id)
        return qs.order_by("-created_at")

    def get_serializer_class(self):
        if self.action == "create":
            return OPDEncounterCreateSerializer
        if self.action in ("update", "partial_update"):
            return OPDEncounterUpdateSerializer
        return OPDEncounterDetailSerializer

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        record_audit_event(
            action="opd.encounter_viewed",
            resource_type="opd_encounter",
            resource_id=str(instance.id),
            actor=request.user,
            request=request,
        )
        return Response(OPDEncounterDetailSerializer(instance).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        encounter = start_encounter_from_visit(
            visit_id=serializer.validated_data["visit"],
            doctor_id=serializer.validated_data.get("doctor"),
            chief_complaint=serializer.validated_data.get("chief_complaint", ""),
            actor=request.user,
            request=request,
        )
        return Response(OPDEncounterDetailSerializer(encounter).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        updated = update_draft_encounter(
            encounter=instance,
            validated_data=serializer.validated_data,
            actor=request.user,
            request=request,
        )
        return Response(OPDEncounterDetailSerializer(updated).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def observations(self, request, pk=None):
        encounter = self.get_object()
        serializer = ClinicalObservationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obs = record_observation(
            encounter=encounter,
            validated_data=serializer.validated_data,
            actor=request.user,
            request=request,
        )
        return Response(ClinicalObservationSerializer(obs).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def finalize(self, request, pk=None):
        encounter = self.get_object()
        finalized = finalize_encounter(encounter=encounter, actor=request.user, request=request)
        return Response(OPDEncounterDetailSerializer(finalized).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def amend(self, request, pk=None):
        encounter = self.get_object()
        serializer = OPDEncounterAmendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        version = amend_finalized_encounter(
            encounter=encounter,
            content=serializer.validated_data["content"],
            diagnosis_summary=serializer.validated_data.get("diagnosis_summary", ""),
            amendment_reason=serializer.validated_data["amendment_reason"],
            actor=request.user,
            request=request,
        )
        return Response(ClinicalNoteVersionSerializer(version).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="fee-override")
    def fee_override(self, request, pk=None):
        encounter = self.get_object()
        serializer = OPDFeeOverrideSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = override_encounter_fee(
            encounter=encounter,
            effective_consultation_fee=serializer.validated_data["effective_consultation_fee"],
            reason=serializer.validated_data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(OPDEncounterDetailSerializer(updated).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="generate-invoice")
    def generate_invoice(self, request, pk=None):
        from apps.invoices.opd_auto import generate_opd_invoice_for_encounter
        from apps.invoices.serializers import InvoiceDetailSerializer, InvoiceLineInputSerializer

        encounter = self.get_object()
        lines_ser = InvoiceLineInputSerializer(data=request.data.get("additional_lines", []), many=True)
        lines_ser.is_valid(raise_exception=True)
        invoice = generate_opd_invoice_for_encounter(
            encounter_id=encounter.id,
            additional_lines=lines_ser.validated_data,
            post_immediately=request.data.get("post_immediately", True),
            actor=request.user,
            request=request,
        )
        return Response(InvoiceDetailSerializer(invoice).data, status=status.HTTP_200_OK)
