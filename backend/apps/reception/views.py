"""API views for Receptionist Portal."""
from datetime import date

from django.utils import timezone
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import HasCRMPermission
from apps.reception.models import Appointment, Visit
from apps.reception.serializers import (
    AppointmentCheckInSerializer,
    AppointmentSerializer,
    CancelWithReasonSerializer,
    VisitQueueSerializer,
    WalkInCheckInSerializer,
)
from apps.reception.services import (
    cancel_appointment,
    cancel_visit,
    check_in_visit,
    create_appointment,
    get_queue_summary,
)


def _parse_date_param(raw: str | None) -> date:
    if not raw:
        return timezone.localdate()
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValidationError({"date": "Invalid ISO date format (YYYY-MM-DD)."}) from exc


class AppointmentViewSet(viewsets.ModelViewSet):
    """Appointment scheduling, check-in, and cancellation."""

    permission_classes = [HasCRMPermission]
    permission_map = {
        "list": "reception.view",
        "retrieve": "reception.view",
        "create": "reception.manage",
        "check_in": "reception.manage",
        "cancel": "reception.manage",
    }
    serializer_class = AppointmentSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = Appointment.objects.select_related("patient", "department", "doctor").all()
        params = self.request.query_params
        if params.get("date"):
            target_date = _parse_date_param(params.get("date"))
            qs = qs.filter(scheduled_at__date=target_date)
        if params.get("department_id"):
            qs = qs.filter(department_id=params["department_id"])
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        return qs.order_by("scheduled_at")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appt = create_appointment(
            validated_data=serializer.validated_data,
            actor=request.user,
            request=request,
        )
        return Response(AppointmentSerializer(appt).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="check-in")
    def check_in(self, request, pk=None):
        appt = self.get_object()
        serializer = AppointmentCheckInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        doctor_id = serializer.validated_data.get("assigned_doctor") or appt.doctor_id
        visit = check_in_visit(
            patient_id=appt.patient_id,
            department_id=appt.department_id,
            assigned_doctor_id=doctor_id,
            visit_type=serializer.validated_data["visit_type"],
            appointment=appt,
            actor=request.user,
            request=request,
        )
        return Response(VisitQueueSerializer(visit).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        appt = self.get_object()
        serializer = CancelWithReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = cancel_appointment(
            appointment=appt,
            reason=serializer.validated_data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(AppointmentSerializer(updated).data, status=status.HTTP_200_OK)


class WalkInCheckInView(APIView):
    """Walk-in patient check-in endpoint."""

    permission_classes = [HasCRMPermission]
    required_permission = "reception.manage"

    def post(self, request):
        serializer = WalkInCheckInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        visit = check_in_visit(
            patient_id=serializer.validated_data["patient"],
            department_id=serializer.validated_data["department"],
            assigned_doctor_id=serializer.validated_data.get("assigned_doctor"),
            visit_type=serializer.validated_data["visit_type"],
            actor=request.user,
            request=request,
        )
        return Response(VisitQueueSerializer(visit).data, status=status.HTTP_201_CREATED)


class CancelVisitView(APIView):
    """Cancel an active visit with a documented reason."""

    permission_classes = [HasCRMPermission]
    required_permission = "reception.manage"

    def post(self, request, pk):
        visit = generics.get_object_or_404(Visit, pk=pk)
        serializer = CancelWithReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = cancel_visit(
            visit=visit,
            reason=serializer.validated_data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(VisitQueueSerializer(updated).data, status=status.HTTP_200_OK)


class ReceptionQueueView(generics.ListAPIView):
    """Paginated reception work queue filtered by date, department, and status."""

    permission_classes = [HasCRMPermission]
    required_permission = "reception.view"
    serializer_class = VisitQueueSerializer

    def get_queryset(self):
        params = self.request.query_params
        queue_date = _parse_date_param(params.get("date"))
        qs = Visit.objects.select_related("patient", "department", "assigned_doctor").filter(visit_date=queue_date)
        if params.get("department_id"):
            qs = qs.filter(department_id=params["department_id"])
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        return qs.order_by("token_number")


class ReceptionQueueSummaryView(APIView):
    """Focused aggregate summary for the reception queue."""

    permission_classes = [HasCRMPermission]
    required_permission = "reception.view"

    def get(self, request):
        queue_date = _parse_date_param(request.query_params.get("date"))
        department_id = request.query_params.get("department_id") or None
        return Response(
            get_queue_summary(queue_date=queue_date, department_id=department_id),
            status=status.HTTP_200_OK,
        )
