"""API views for Doctor Portal."""
from datetime import date

from django.utils import timezone
from rest_framework import generics, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import record_audit_event
from apps.core.permissions import HasCRMPermission
from apps.doctor_portal.models import DoctorDelegation
from apps.doctor_portal.serializers import DoctorDelegationSerializer, DoctorFollowUpSerializer
from apps.doctor_portal.services import (
    get_assigned_appointments_queryset,
    get_assigned_queue_queryset,
    get_authorized_patient_summary,
    get_doctor_dashboard_summary,
    get_follow_up_tasks_queryset,
)
from apps.opd.serializers import OPDQueueItemSerializer
from apps.reception.serializers import AppointmentSerializer


def _parse_date_param(raw: str | None) -> date:
    if not raw:
        return timezone.localdate()
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValidationError({"date": "Invalid ISO date format (YYYY-MM-DD)."}) from exc


class DoctorDashboardView(APIView):
    permission_classes = [HasCRMPermission]
    required_permission = "doctor.view"

    def get(self, request):
        target_date = _parse_date_param(request.query_params.get("date"))
        return Response(
            get_doctor_dashboard_summary(user=request.user, target_date=target_date),
            status=status.HTTP_200_OK,
        )


class DoctorQueueView(generics.ListAPIView):
    permission_classes = [HasCRMPermission]
    required_permission = "doctor.view"
    serializer_class = OPDQueueItemSerializer

    def get_queryset(self):
        target_date = _parse_date_param(self.request.query_params.get("date"))
        status_filter = self.request.query_params.get("status") or None
        return get_assigned_queue_queryset(user=self.request.user, queue_date=target_date, status_filter=status_filter)


class DoctorAppointmentsView(generics.ListAPIView):
    permission_classes = [HasCRMPermission]
    required_permission = "doctor.view"
    serializer_class = AppointmentSerializer

    def get_queryset(self):
        target_date = _parse_date_param(self.request.query_params.get("date"))
        return get_assigned_appointments_queryset(user=self.request.user, target_date=target_date)


class DoctorFollowUpsView(generics.ListAPIView):
    permission_classes = [HasCRMPermission]
    required_permission = "doctor.view"
    serializer_class = DoctorFollowUpSerializer

    def get_queryset(self):
        return get_follow_up_tasks_queryset(user=self.request.user)


class DoctorPatientSummaryView(APIView):
    permission_classes = [HasCRMPermission]
    required_permission = "doctor.view"

    def get(self, request, patient_id):
        summary = get_authorized_patient_summary(
            user=request.user,
            patient_id=patient_id,
            request=request,
        )
        return Response(summary, status=status.HTTP_200_OK)


class DoctorDelegationViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCRMPermission]
    permission_map = {
        "list": "doctor.view",
        "retrieve": "doctor.view",
        "create": "doctor.manage_delegations",
        "partial_update": "doctor.manage_delegations",
    }
    serializer_class = DoctorDelegationSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return DoctorDelegation.objects.select_related("delegating_doctor", "delegate_doctor").all()

    def perform_create(self, serializer):
        delegation = serializer.save(created_by=self.request.user, updated_by=self.request.user)
        record_audit_event(
            action="doctor_portal.delegation_created",
            resource_type="doctor_delegation",
            resource_id=str(delegation.id),
            actor=self.request.user,
            request=self.request,
        )
