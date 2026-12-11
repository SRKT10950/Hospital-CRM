"""API views for IPD Admissions, Bed Availability, Transfers, and Daily Charges."""
from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import record_audit_event
from apps.core.permissions import HasCRMPermission
from apps.ipd.models import IPDAdmission, IPDVitalSign
from apps.ipd.serializers import (
    IPDAdmissionCreateSerializer,
    IPDAdmissionDetailSerializer,
    IPDAdmissionListSerializer,
    IPDCancelSerializer,
    IPDCaptureChargeSerializer,
    IPDConfirmSerializer,
    IPDDailyChargeSerializer,
    IPDTransferCreateSerializer,
    IPDVitalSignAmendSerializer,
    IPDVitalSignCreateSerializer,
    IPDVitalSignSerializer,
)
from apps.ipd.services import (
    cancel_admission,
    capture_daily_charge,
    confirm_admission,
    create_admission,
    get_ward_bed_availability,
    mark_discharge_ready,
    transfer_bed,
)
from apps.ipd.vitals_services import amend_ipd_vital, record_ipd_vital, to_fhir_observation


class IPDAdmissionViewSet(viewsets.ModelViewSet):
    """Inpatient admissions, bed allocation, transfers, daily charges, and discharge-ready transitions."""

    permission_classes = [HasCRMPermission]
    permission_map = {
        "list": "ipd.view",
        "retrieve": "ipd.view",
        "create": "ipd.manage",
        "confirm": "ipd.manage",
        "transfer": "ipd.manage",
        "charges": "ipd.manage",
        "discharge_ready": "ipd.manage",
        "cancel": "ipd.manage",
        "vitals": "ipd.view",
    }
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = (
            IPDAdmission.objects.select_related(
                "hospital",
                "patient",
                "admitting_doctor",
                "current_bed",
                "current_bed__ward",
                "source_visit",
            )
            .prefetch_related(
                "bed_assignments__bed__ward",
                "transfers__from_bed__ward",
                "transfers__to_bed__ward",
                "transfers__actor",
                "daily_charges__service_catalog",
            )
            .order_by("-created_at")
        )
        params = self.request.query_params
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        if params.get("patient_id"):
            qs = qs.filter(patient_id=params["patient_id"])
        if params.get("ward_id"):
            qs = qs.filter(current_bed__ward_id=params["ward_id"])
        search = (params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(admission_number__icontains=search)
                | Q(patient__mrn__icontains=search)
                | Q(patient__legal_name__icontains=search)
            )
        return qs

    def get_serializer_class(self):
        if self.action == "list":
            return IPDAdmissionListSerializer
        if self.action == "create":
            return IPDAdmissionCreateSerializer
        return IPDAdmissionDetailSerializer

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        record_audit_event(
            action="ipd.admission_viewed",
            resource_type="ipd_admission",
            resource_id=str(instance.id),
            actor=request.user,
            request=request,
        )
        return Response(IPDAdmissionDetailSerializer(instance).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        admission = create_admission(
            patient_id=data["patient"],
            hospital_id=data.get("hospital"),
            admitting_doctor_id=data.get("admitting_doctor"),
            source_visit_id=data.get("source_visit"),
            admission_source=data.get("admission_source", "direct"),
            bed_id=data.get("bed"),
            reason_for_admission=data.get("reason_for_admission", ""),
            notes=data.get("notes", ""),
            actor=request.user,
            request=request,
        )
        return Response(IPDAdmissionDetailSerializer(admission).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="confirm")
    def confirm(self, request, pk=None):
        serializer = IPDConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        admission = confirm_admission(
            admission_id=self.get_object().id,
            bed_id=serializer.validated_data["bed"],
            actor=request.user,
            request=request,
        )
        return Response(IPDAdmissionDetailSerializer(admission).data)

    @action(detail=True, methods=["post"], url_path="transfer")
    def transfer(self, request, pk=None):
        serializer = IPDTransferCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        admission = transfer_bed(
            admission_id=self.get_object().id,
            to_bed_id=serializer.validated_data["to_bed"],
            reason=serializer.validated_data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(IPDAdmissionDetailSerializer(admission).data)

    @action(detail=True, methods=["post"], url_path="charges")
    def charges(self, request, pk=None):
        serializer = IPDCaptureChargeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        charge = capture_daily_charge(
            admission_id=self.get_object().id,
            service_catalog_id=data["service_catalog"],
            service_date=data.get("service_date"),
            quantity=data.get("quantity"),
            notes=data.get("notes", ""),
            actor=request.user,
            request=request,
        )
        return Response(IPDDailyChargeSerializer(charge).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="discharge-ready")
    def discharge_ready(self, request, pk=None):
        admission = mark_discharge_ready(
            admission_id=self.get_object().id,
            actor=request.user,
            request=request,
        )
        return Response(IPDAdmissionDetailSerializer(admission).data)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        serializer = IPDCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        admission = cancel_admission(
            admission_id=self.get_object().id,
            reason=serializer.validated_data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(IPDAdmissionDetailSerializer(admission).data)


class WardBedAvailabilityView(APIView):
    """Ward & bed availability overview for inpatient census and bed selection."""

    permission_classes = [HasCRMPermission]
    required_permission = "ipd.view"

    def get(self, request):
        return Response({"results": get_ward_bed_availability()})


class IPDAdmissionVitalsView(APIView):
    """List chronological IPD vital trends or record a new vital reading."""

    permission_classes = [HasCRMPermission]
    permission_map = {"get": "ipd.view", "post": "ipd.manage"}

    def get(self, request, admission_id):
        qs = (
            IPDVitalSign.objects.select_related("vital_definition", "recorded_by")
            .prefetch_related("amendments__amended_by")
            .filter(admission_id=admission_id)
            .order_by("-effective_at", "-created_at")
        )
        vital_code = request.query_params.get("vital_code")
        if vital_code:
            qs = qs.filter(vital_code_snapshot=vital_code)
        return Response({"results": IPDVitalSignSerializer(qs[:100], many=True).data})

    def post(self, request, admission_id):
        serializer = IPDVitalSignCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        vital = record_ipd_vital(
            admission_id=admission_id,
            vital_definition_id=data["vital_definition"],
            value_numeric=data.get("value_numeric"),
            systolic_value=data.get("systolic_value"),
            diastolic_value=data.get("diastolic_value"),
            unit=data.get("unit", ""),
            effective_at=data.get("effective_at"),
            note=data.get("note", ""),
            actor=request.user,
            request=request,
        )
        return Response(IPDVitalSignSerializer(vital).data, status=status.HTTP_201_CREATED)


class IPDVitalAmendView(APIView):
    """Amend an IPD vital reading while preserving amendment history."""

    permission_classes = [HasCRMPermission]
    required_permission = "ipd.manage"

    def post(self, request, vital_id):
        serializer = IPDVitalSignAmendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        vital = amend_ipd_vital(
            vital_id=vital_id,
            value_numeric=data.get("value_numeric"),
            systolic_value=data.get("systolic_value"),
            diastolic_value=data.get("diastolic_value"),
            unit=data.get("unit", ""),
            note=data.get("note"),
            reason=data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(IPDVitalSignSerializer(vital).data, status=status.HTTP_200_OK)


class IPDAdmissionVitalsFhirView(APIView):
    """ABDM-compatible FHIR Observation bundle for an IPD admission's vitals."""

    permission_classes = [HasCRMPermission]
    required_permission = "ipd.view"

    def get(self, request, admission_id):
        qs = (
            IPDVitalSign.objects.select_related("vital_definition")
            .filter(admission_id=admission_id)
            .order_by("-effective_at")[:100]
        )
        return Response(
            {
                "resourceType": "Bundle",
                "type": "collection",
                "entry": [{"resource": to_fhir_observation(v)} for v in qs],
            }
        )
