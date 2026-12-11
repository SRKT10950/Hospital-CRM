"""API views for Invoices."""
from django.db.models import Q
from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from apps.core.audit import record_audit_event
from apps.core.permissions import HasCRMPermission
from apps.invoices.models import Invoice, InvoiceAdjustment
from apps.invoices.pdf import render_adjustment_pdf, render_invoice_pdf
from apps.invoices.serializers import (
    InvoiceAdjustmentCreateSerializer,
    InvoiceAdjustmentSerializer,
    InvoiceCreateSerializer,
    InvoiceDetailSerializer,
    InvoiceListSerializer,
    InvoicePostSerializer,
    InvoiceUpdateSerializer,
    InvoiceVoidSerializer,
)
from apps.invoices.services import (
    create_draft_invoice,
    create_invoice_adjustment,
    post_invoice,
    update_draft_invoice,
    void_invoice,
)


class InvoiceViewSet(viewsets.ModelViewSet):
    """Invoice draft builder, server-side pricing, posting, void, and credit/debit adjustments."""

    permission_classes = [HasCRMPermission]
    permission_map = {
        "list": "invoices.view",
        "retrieve": "invoices.view",
        "create": "invoices.manage",
        "update": "invoices.manage",
        "partial_update": "invoices.manage",
        "post_invoice": ["invoices.post", "invoices.manage"],
        "void_invoice": ["invoices.void", "invoices.manage"],
        "adjustments": ["invoices.adjust", "invoices.manage"],
        "pdf": "invoices.view",
        "adjustment_pdf": "invoices.view",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = (
            Invoice.objects.select_related(
                "hospital",
                "patient",
                "visit",
                "posted_by",
                "voided_by",
            )
            .prefetch_related("lines__service_catalog", "lines__tax_code", "adjustments__issued_by")
            .order_by("-created_at")
        )
        params = self.request.query_params
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        if params.get("source_type"):
            qs = qs.filter(source_type=params["source_type"])
        if params.get("patient_id"):
            qs = qs.filter(patient_id=params["patient_id"])
        if params.get("visit_id"):
            qs = qs.filter(visit_id=params["visit_id"])
        search = (params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(invoice_number__icontains=search)
                | Q(patient__mrn__icontains=search)
                | Q(patient__legal_name__icontains=search)
                | Q(visit__visit_number__icontains=search)
            )
        return qs

    def get_serializer_class(self):
        if self.action == "list":
            return InvoiceListSerializer
        if self.action == "create":
            return InvoiceCreateSerializer
        if self.action in ("update", "partial_update"):
            return InvoiceUpdateSerializer
        return InvoiceDetailSerializer

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        record_audit_event(
            action="invoice.viewed",
            resource_type="invoice",
            resource_id=str(instance.id),
            actor=request.user,
            request=request,
        )
        return Response(InvoiceDetailSerializer(instance).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        invoice = create_draft_invoice(
            patient_id=data["patient"],
            hospital_id=data.get("hospital"),
            visit_id=data.get("visit"),
            admission_id=data.get("admission_id"),
            invoice_discount_amount=data.get("invoice_discount_amount"),
            notes=data.get("notes", ""),
            lines=data.get("lines", []),
            actor=request.user,
            request=request,
        )
        return Response(InvoiceDetailSerializer(invoice).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_draft_invoice(
            invoice_id=instance.id,
            validated_data=serializer.validated_data,
            actor=request.user,
            request=request,
        )
        return Response(InvoiceDetailSerializer(updated).data)

    @action(detail=True, methods=["post"], url_path="post")
    def post_invoice(self, request, pk=None):
        serializer = InvoicePostSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        idempotency_key = serializer.validated_data.get("idempotency_key") or request.headers.get(
            "Idempotency-Key", ""
        )
        invoice = post_invoice(
            invoice_id=self.get_object().id,
            idempotency_key=idempotency_key,
            actor=request.user,
            request=request,
        )
        return Response(InvoiceDetailSerializer(invoice).data)

    @action(detail=True, methods=["post"], url_path="void")
    def void_invoice(self, request, pk=None):
        serializer = InvoiceVoidSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        invoice = void_invoice(
            invoice_id=self.get_object().id,
            reason=serializer.validated_data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(InvoiceDetailSerializer(invoice).data)

    @action(detail=True, methods=["post"], url_path="adjustments")
    def adjustments(self, request, pk=None):
        serializer = InvoiceAdjustmentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        adjustment = create_invoice_adjustment(
            invoice_id=self.get_object().id,
            adjustment_type=serializer.validated_data["adjustment_type"],
            amount=serializer.validated_data["amount"],
            reason=serializer.validated_data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(InvoiceAdjustmentSerializer(adjustment).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="pdf")
    def pdf(self, request, pk=None):
        invoice = self.get_object()
        reprint = request.query_params.get("reprint") in ("1", "true", "yes")
        pdf_bytes = render_invoice_pdf(invoice, reprint=reprint)
        record_audit_event(
            action="invoice.pdf_downloaded",
            resource_type="invoice",
            resource_id=str(invoice.id),
            actor=request.user,
            request=request,
            changed_fields={"reprint": reprint},
        )
        filename = f"{invoice.invoice_number or 'draft-invoice'}.pdf"
        resp = HttpResponse(pdf_bytes, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{filename}"'
        return resp

    @action(detail=True, methods=["get"], url_path=r"adjustments/(?P<adj_id>[^/.]+)/pdf")
    def adjustment_pdf(self, request, pk=None, adj_id=None):
        invoice = self.get_object()
        adj = InvoiceAdjustment.objects.select_related("invoice__hospital", "invoice__patient", "issued_by").filter(
            id=adj_id, invoice=invoice
        ).first()
        if adj is None:
            raise NotFound("Invoice adjustment not found.")
        reprint = request.query_params.get("reprint") in ("1", "true", "yes")
        pdf_bytes = render_adjustment_pdf(adj, reprint=reprint)
        record_audit_event(
            action="invoice.adjustment_pdf_downloaded",
            resource_type="invoice_adjustment",
            resource_id=str(adj.id),
            actor=request.user,
            request=request,
        )
        resp = HttpResponse(pdf_bytes, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{adj.adjustment_number}.pdf"'
        return resp
