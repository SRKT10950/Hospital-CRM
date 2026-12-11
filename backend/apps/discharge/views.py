"""API views for Discharge planning, final invoice generation, completion, and amendments."""
from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.audit import record_audit_event
from apps.core.permissions import HasCRMPermission
from apps.discharge.models import Discharge
from apps.discharge.serializers import (
    DischargeAmendmentSerializer,
    DischargeAmendSerializer,
    DischargeCreateSerializer,
    DischargeDetailSerializer,
    DischargeListSerializer,
    DischargeUpdateSerializer,
)
from apps.discharge.services import (
    amend_completed_discharge,
    complete_discharge,
    create_discharge_plan,
    generate_final_ipd_invoice,
    update_discharge_plan,
)
from apps.invoices.serializers import InvoiceDetailSerializer


class DischargeViewSet(viewsets.ModelViewSet):
    """Discharge planning, clinical/financial clearances, completion, and amendments."""

    permission_classes = [HasCRMPermission]
    permission_map = {
        "list": "discharge.view",
        "retrieve": "discharge.view",
        "create": "discharge.manage",
        "update": "discharge.manage",
        "partial_update": "discharge.manage",
        "generate_final_invoice": "discharge.manage",
        "complete": "discharge.authorize",
        "amend": "discharge.manage",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = (
            Discharge.objects.select_related(
                "admission",
                "admission__patient",
                "admission__hospital",
                "authorized_by",
            )
            .prefetch_related("amendments__author")
            .order_by("-created_at")
        )
        params = self.request.query_params
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        if params.get("patient_id"):
            qs = qs.filter(admission__patient_id=params["patient_id"])
        search = (params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(admission__admission_number__icontains=search)
                | Q(admission__patient__mrn__icontains=search)
                | Q(admission__patient__legal_name__icontains=search)
            )
        return qs

    def get_serializer_class(self):
        if self.action == "list":
            return DischargeListSerializer
        if self.action == "create":
            return DischargeCreateSerializer
        if self.action in ("update", "partial_update"):
            return DischargeUpdateSerializer
        return DischargeDetailSerializer

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        record_audit_event(
            action="discharge.viewed",
            resource_type="discharge",
            resource_id=str(instance.id),
            actor=request.user,
            request=request,
        )
        return Response(DischargeDetailSerializer(instance).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        discharge = create_discharge_plan(
            admission_id=data["admission"],
            planned_at=data.get("planned_at"),
            summary=data.get("summary", ""),
            instructions=data.get("instructions", ""),
            follow_up_plan=data.get("follow_up_plan", ""),
            require_financial_clearance=data.get("require_financial_clearance"),
            actor=request.user,
            request=request,
        )
        return Response(DischargeDetailSerializer(discharge).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_discharge_plan(
            discharge_id=instance.id,
            validated_data=serializer.validated_data,
            actor=request.user,
            request=request,
        )
        return Response(DischargeDetailSerializer(updated).data)

    @action(detail=True, methods=["post"], url_path="generate-final-invoice")
    def generate_final_invoice(self, request, pk=None):
        invoice = generate_final_ipd_invoice(
            discharge_id=self.get_object().id,
            actor=request.user,
            request=request,
        )
        return Response(InvoiceDetailSerializer(invoice).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="complete")
    def complete(self, request, pk=None):
        discharge = complete_discharge(
            discharge_id=self.get_object().id,
            actor=request.user,
            request=request,
        )
        return Response(DischargeDetailSerializer(discharge).data)

    @action(detail=True, methods=["post"], url_path="amend")
    def amend(self, request, pk=None):
        serializer = DischargeAmendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        amendment = amend_completed_discharge(
            discharge_id=self.get_object().id,
            summary=data["summary"],
            instructions=data["instructions"],
            follow_up_plan=data.get("follow_up_plan", ""),
            reason=data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(DischargeAmendmentSerializer(amendment).data, status=status.HTTP_201_CREATED)
