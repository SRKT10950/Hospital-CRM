"""API views for System Settings."""
from django.db import IntegrityError
from django.http import FileResponse
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import record_audit_event
from apps.core.exceptions import ConflictError
from apps.core.models import AuditEvent
from apps.core.permissions import HasCRMPermission
from apps.settings_catalog.branding import (
    get_cached_branding,
    invalidate_branding_cache,
    open_branding_asset,
    save_branding_asset,
)
from apps.settings_catalog.models import (
    Bed,
    ConfigurableStatus,
    Department,
    DoctorProfile,
    HospitalProfile,
    InvoiceSequence,
    PaymentMethod,
    ServiceCatalog,
    TaxCode,
    VitalSignDefinition,
    Ward,
)
from apps.settings_catalog.serializers import (
    BedSerializer,
    ConfigurableStatusSerializer,
    DepartmentSerializer,
    DoctorProfileSerializer,
    HospitalProfileSerializer,
    InvoiceSequenceSerializer,
    PaymentMethodSerializer,
    ServiceCatalogSerializer,
    SettingsAuditSerializer,
    TaxCodeSerializer,
    VitalSignDefinitionSerializer,
    WardSerializer,
)


class BaseSettingsViewSet(viewsets.ModelViewSet):
    """Base ViewSet for configuration catalogues with role gating, audit, and safe deactivation."""

    permission_classes = [HasCRMPermission]
    permission_map = {
        "list": ["settings.view", "settings.manage"],
        "retrieve": ["settings.view", "settings.manage"],
        "create": "settings.manage",
        "update": "settings.manage",
        "partial_update": "settings.manage",
        "destroy": "settings.manage",
        "deactivate": "settings.manage",
        "activate": "settings.manage",
        "upload_branding": "settings.manage",
    }
    settings_resource_type = "item"

    def get_queryset(self):
        qs = super().get_queryset()
        is_active = self.request.query_params.get("is_active")
        if is_active in ("true", "false"):
            qs = qs.filter(is_active=(is_active == "true"))
        return qs

    def perform_create(self, serializer):
        try:
            instance = serializer.save(created_by=self.request.user, updated_by=self.request.user)
        except IntegrityError as exc:
            raise ConflictError("A configuration record with these unique values already exists.") from exc
        record_audit_event(
            action="settings.created",
            resource_type=f"settings.{self.settings_resource_type}",
            resource_id=str(instance.id),
            actor=self.request.user,
            request=self.request,
            changed_fields={"fields": list(serializer.validated_data.keys())},
        )

    def perform_update(self, serializer):
        try:
            instance = serializer.save(
                updated_by=self.request.user,
                version=serializer.instance.version + 1,
            )
        except IntegrityError as exc:
            raise ConflictError("Update conflicts with an existing configuration record.") from exc
        record_audit_event(
            action="settings.updated",
            resource_type=f"settings.{self.settings_resource_type}",
            resource_id=str(instance.id),
            actor=self.request.user,
            request=self.request,
            changed_fields={"fields": list(serializer.validated_data.keys())},
        )

    def destroy(self, request, *args, **kwargs):
        raise ConflictError("Configuration records cannot be deleted; deactivate instead.")

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        instance = self.get_object()
        if not instance.is_active:
            raise ConflictError("Configuration record is already inactive.")
        instance.is_active = False
        instance.updated_by = request.user
        instance.version += 1
        instance.save(update_fields=["is_active", "updated_by", "version", "updated_at"])
        record_audit_event(
            action="settings.deactivated",
            resource_type=f"settings.{self.settings_resource_type}",
            resource_id=str(instance.id),
            actor=request.user,
            request=request,
        )
        return Response(self.get_serializer(instance).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        instance = self.get_object()
        if instance.is_active:
            raise ConflictError("Configuration record is already active.")
        instance.is_active = True
        instance.updated_by = request.user
        instance.version += 1
        instance.save(update_fields=["is_active", "updated_by", "version", "updated_at"])
        record_audit_event(
            action="settings.activated",
            resource_type=f"settings.{self.settings_resource_type}",
            resource_id=str(instance.id),
            actor=request.user,
            request=request,
        )
        return Response(self.get_serializer(instance).data, status=status.HTTP_200_OK)


class HospitalProfileViewSet(BaseSettingsViewSet):
    queryset = HospitalProfile.objects.all()
    serializer_class = HospitalProfileSerializer
    settings_resource_type = "hospital"

    def perform_create(self, serializer):
        super().perform_create(serializer)
        invalidate_branding_cache()

    def perform_update(self, serializer):
        super().perform_update(serializer)
        invalidate_branding_cache()

    @action(
        detail=True,
        methods=["post"],
        url_path="upload-branding",
        parser_classes=[MultiPartParser, FormParser],
    )
    def upload_branding(self, request, pk=None):
        hospital = self.get_object()
        asset_type = request.data.get("asset_type", "")
        uploaded_file = request.FILES.get("file")
        url = save_branding_asset(hospital=hospital, asset_type=asset_type, uploaded_file=uploaded_file)
        record_audit_event(
            action="settings.branding_uploaded",
            resource_type="settings.hospital",
            resource_id=str(hospital.id),
            actor=request.user,
            request=request,
            changed_fields={"asset_type": asset_type},
        )
        return Response({"asset_type": asset_type, "url": url}, status=status.HTTP_200_OK)


class PublicBrandingView(APIView):
    """Public read-only cached hospital branding for login, header, and browser chrome."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response(get_cached_branding())


class PublicBrandingAssetView(APIView):
    """Public read-only streaming endpoint for uploaded hospital branding images."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, asset_type):
        file_handle, content_type, filename = open_branding_asset(asset_type)
        return FileResponse(file_handle, content_type=content_type, filename=filename)


class DepartmentViewSet(BaseSettingsViewSet):
    queryset = Department.objects.select_related("hospital").all()
    serializer_class = DepartmentSerializer
    settings_resource_type = "department"


class DoctorProfileViewSet(BaseSettingsViewSet):
    queryset = DoctorProfile.objects.select_related("department").all()
    serializer_class = DoctorProfileSerializer
    settings_resource_type = "doctor"


class TaxCodeViewSet(BaseSettingsViewSet):
    queryset = TaxCode.objects.all()
    serializer_class = TaxCodeSerializer
    settings_resource_type = "tax_code"


class ServiceCatalogViewSet(BaseSettingsViewSet):
    queryset = ServiceCatalog.objects.select_related("tax_code").all()
    serializer_class = ServiceCatalogSerializer
    settings_resource_type = "service"


class WardViewSet(BaseSettingsViewSet):
    queryset = Ward.objects.select_related("hospital").all()
    serializer_class = WardSerializer
    settings_resource_type = "ward"


class BedViewSet(BaseSettingsViewSet):
    queryset = Bed.objects.select_related("ward").all()
    serializer_class = BedSerializer
    settings_resource_type = "bed"


class PaymentMethodViewSet(BaseSettingsViewSet):
    queryset = PaymentMethod.objects.all()
    serializer_class = PaymentMethodSerializer
    settings_resource_type = "payment_method"


class InvoiceSequenceViewSet(BaseSettingsViewSet):
    queryset = InvoiceSequence.objects.select_related("hospital").all()
    serializer_class = InvoiceSequenceSerializer
    settings_resource_type = "invoice_sequence"


class ConfigurableStatusViewSet(BaseSettingsViewSet):
    queryset = ConfigurableStatus.objects.all()
    serializer_class = ConfigurableStatusSerializer
    settings_resource_type = "status"

    def get_queryset(self):
        qs = super().get_queryset()
        domain = self.request.query_params.get("domain")
        if domain:
            qs = qs.filter(domain=domain)
        return qs


class VitalSignDefinitionViewSet(BaseSettingsViewSet):
    queryset = VitalSignDefinition.objects.all()
    serializer_class = VitalSignDefinitionSerializer
    settings_resource_type = "vital_definition"


class SettingsAuditView(generics.ListAPIView):
    """Paginated audit history for configuration changes."""

    permission_classes = [HasCRMPermission]
    required_permission = "settings.manage"
    serializer_class = SettingsAuditSerializer

    def get_queryset(self):
        return AuditEvent.objects.select_related("actor").filter(resource_type__startswith="settings.")
