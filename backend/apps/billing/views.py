"""API views for Billing, Payments, Allocations, Refunds, Balance, and Daily Summary."""
from datetime import date

from django.db.models import Q
from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.models import Payment, Refund
from apps.invoices.pdf import render_payment_receipt_pdf, render_refund_pdf
from apps.billing.serializers import (
    PaymentAllocateSerializer,
    PaymentCallbackSerializer,
    PaymentCollectSerializer,
    PaymentDetailSerializer,
    PaymentListSerializer,
    RefundRejectSerializer,
    RefundRequestSerializer,
    RefundSerializer,
)
from apps.billing.services import (
    allocate_payment,
    approve_refund,
    collect_payment,
    get_daily_collection_summary,
    get_patient_balance_summary,
    process_payment_callback,
    reject_pci_fields,
    reject_refund,
    request_refund,
    verify_webhook_signature,
)
from apps.core.audit import record_audit_event
from apps.core.permissions import HasCRMPermission


class PaymentViewSet(viewsets.ModelViewSet):
    """Collect payments, allocate to posted invoices, view receipts, and handle provider callbacks."""

    permission_classes = [HasCRMPermission]
    permission_map = {
        "list": "billing.view",
        "retrieve": "billing.view",
        "create": "billing.collect",
        "allocate": "billing.collect",
        "pdf": "billing.view",
    }
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = (
            Payment.objects.select_related("hospital", "patient", "payment_method", "received_by", "receipt")
            .prefetch_related("allocations__invoice", "refunds__requested_by", "refunds__approved_by")
            .order_by("-received_at")
        )
        params = self.request.query_params
        if params.get("patient_id"):
            qs = qs.filter(patient_id=params["patient_id"])
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        if params.get("payment_method_id"):
            qs = qs.filter(payment_method_id=params["payment_method_id"])
        search = (params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(receipt__receipt_number__icontains=search)
                | Q(external_reference__icontains=search)
                | Q(patient__mrn__icontains=search)
                | Q(patient__legal_name__icontains=search)
            )
        return qs

    def get_serializer_class(self):
        if self.action == "list":
            return PaymentListSerializer
        if self.action == "create":
            return PaymentCollectSerializer
        return PaymentDetailSerializer

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        record_audit_event(
            action="billing.payment_viewed",
            resource_type="payment",
            resource_id=str(instance.id),
            actor=request.user,
            request=request,
        )
        return Response(PaymentDetailSerializer(instance).data)

    def create(self, request, *args, **kwargs):
        reject_pci_fields(request.data)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        payment, duplicate = collect_payment(
            patient_id=data["patient"],
            payment_method_id=data["payment_method"],
            amount=data["amount"],
            idempotency_key=data.get("idempotency_key") or request.headers.get("Idempotency-Key", ""),
            hospital_id=data.get("hospital"),
            external_reference=data.get("external_reference", ""),
            notes=data.get("notes", ""),
            allocations=data.get("allocations", []),
            actor=request.user,
            request=request,
        )
        http_status = status.HTTP_200_OK if duplicate else status.HTTP_201_CREATED
        return Response(PaymentDetailSerializer(payment).data, status=http_status)

    @action(detail=True, methods=["post"], url_path="allocate")
    def allocate(self, request, pk=None):
        serializer = PaymentAllocateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payment = allocate_payment(
            payment_id=self.get_object().id,
            allocations=serializer.validated_data["allocations"],
            actor=request.user,
            request=request,
        )
        return Response(PaymentDetailSerializer(payment).data)

    @action(
        detail=False,
        methods=["post"],
        url_path="callback",
        permission_classes=[AllowAny],
        authentication_classes=[],
    )
    def callback(self, request):
        raw_body = request.body
        verify_webhook_signature(
            raw_body=raw_body,
            signature_header=request.headers.get("X-Webhook-Signature"),
        )
        reject_pci_fields(request.data)
        serializer = PaymentCallbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payment, duplicate = process_payment_callback(
            raw_body=raw_body,
            signature_header=request.headers.get("X-Webhook-Signature"),
            payload=serializer.validated_data,
            request=request,
        )
        return Response(
            {
                "duplicate": duplicate,
                "payment": PaymentDetailSerializer(payment).data,
            },
            status=status.HTTP_200_OK if duplicate else status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"], url_path="pdf")
    def pdf(self, request, pk=None):
        payment = self.get_object()
        advance_voucher = request.query_params.get("advance_voucher") in ("1", "true", "yes")
        reprint = request.query_params.get("reprint") in ("1", "true", "yes")
        pdf_bytes = render_payment_receipt_pdf(payment, advance_voucher=advance_voucher, reprint=reprint)
        record_audit_event(
            action="billing.receipt_pdf_downloaded",
            resource_type="payment",
            resource_id=str(payment.id),
            actor=request.user,
            request=request,
            changed_fields={"advance_voucher": advance_voucher, "reprint": reprint},
        )
        receipt_no = payment.receipt.receipt_number if hasattr(payment, "receipt") else str(payment.id)[:12]
        disposition = "inline" if request.query_params.get("inline") in ("1", "true", "yes") else "attachment"
        resp = HttpResponse(pdf_bytes, content_type="application/pdf")
        resp["Content-Disposition"] = f'{disposition}; filename="{receipt_no}.pdf"'
        return resp


class RefundViewSet(viewsets.ModelViewSet):
    """Refund request, approval, and rejection workflow."""

    permission_classes = [HasCRMPermission]
    permission_map = {
        "list": "billing.view",
        "retrieve": "billing.view",
        "create": "billing.refund_request",
        "approve": "billing.refund_approve",
        "reject": "billing.refund_approve",
        "pdf": "billing.view",
    }
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = Refund.objects.select_related(
            "payment",
            "payment__patient",
            "invoice",
            "requested_by",
            "approved_by",
        ).order_by("-requested_at")
        if self.request.query_params.get("status"):
            qs = qs.filter(status=self.request.query_params["status"])
        if self.request.query_params.get("patient_id"):
            qs = qs.filter(payment__patient_id=self.request.query_params["patient_id"])
        return qs

    def get_serializer_class(self):
        if self.action == "create":
            return RefundRequestSerializer
        return RefundSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        refund = request_refund(
            payment_id=data["payment"],
            invoice_id=data.get("invoice"),
            amount=data["amount"],
            reason=data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(RefundSerializer(refund).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        refund = approve_refund(refund_id=self.get_object().id, actor=request.user, request=request)
        return Response(RefundSerializer(refund).data)

    @action(detail=True, methods=["get"], url_path="pdf")
    def pdf(self, request, pk=None):
        refund = self.get_object()
        reprint = request.query_params.get("reprint") in ("1", "true", "yes")
        pdf_bytes = render_refund_pdf(refund, reprint=reprint)
        record_audit_event(
            action="billing.refund_pdf_downloaded",
            resource_type="refund",
            resource_id=str(refund.id),
            actor=request.user,
            request=request,
        )
        resp = HttpResponse(pdf_bytes, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{refund.refund_number}.pdf"'
        return resp

    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, pk=None):
        serializer = RefundRejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        refund = reject_refund(
            refund_id=self.get_object().id,
            reason=serializer.validated_data["reason"],
            actor=request.user,
            request=request,
        )
        return Response(RefundSerializer(refund).data)

    @action(detail=True, methods=["get"], url_path="pdf")
    def pdf(self, request, pk=None):
        refund = self.get_object()
        reprint = request.query_params.get("reprint") in ("1", "true", "yes")
        pdf_bytes = render_refund_pdf(refund, reprint=reprint)
        record_audit_event(
            action="billing.refund_pdf_downloaded",
            resource_type="refund",
            resource_id=str(refund.id),
            actor=request.user,
            request=request,
        )
        resp = HttpResponse(pdf_bytes, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{refund.refund_number}.pdf"'
        return resp


class PatientBalanceView(APIView):
    """Patient outstanding balance and open posted invoices."""

    permission_classes = [HasCRMPermission]
    required_permission = "billing.view"

    def get(self, request, patient_id):
        summary = get_patient_balance_summary(patient_id=patient_id)
        return Response(summary)


class DailyCollectionSummaryView(APIView):
    """Daily collection summary grouped by payment method."""

    permission_classes = [HasCRMPermission]
    required_permission = "billing.view"

    def get(self, request):
        raw_date = request.query_params.get("date")
        target_date = None
        if raw_date:
            try:
                target_date = date.fromisoformat(raw_date.strip())
            except ValueError as exc:
                raise ValidationError({"date": "Invalid ISO date format (YYYY-MM-DD)."}) from exc
        summary = get_daily_collection_summary(summary_date=target_date)
        return Response(summary)
