"""Services for unified Patient Record timeline, section permissions, and private document access."""
import uuid
from datetime import date, datetime, time

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.billing.models import Payment
from apps.core.audit import record_audit_event
from apps.discharge.models import Discharge
from apps.invoices.models import Invoice
from apps.ipd.models import IPDAdmission
from apps.opd.models import OPDEncounter
from apps.patient_record.models import PatientDocument
from apps.patient_record.storage import open_private_document, save_private_document
from apps.patients.models import Patient

ALL_SECTIONS = ("opd", "ipd", "discharge", "billing", "documents")

SECTION_PERMISSIONS = {
    "opd": ("opd.view", "doctor.view"),
    "ipd": ("ipd.view",),
    "discharge": ("discharge.view",),
    "billing": ("invoices.view", "billing.view"),
    "documents": ("patient_record.view_documents", "patient_record.view"),
}


def _has_any_perm(user, codes: tuple[str, ...]) -> bool:
    if getattr(user, "is_superuser", False):
        return True
    return any(user.has_crm_permission(code) for code in codes)


def _date_bounds(date_from: date | None, date_to: date | None):
    tz = timezone.get_current_timezone()
    dt_from = timezone.make_aware(datetime.combine(date_from, time.min), tz) if date_from else None
    dt_to = timezone.make_aware(datetime.combine(date_to, time.max), tz) if date_to else None
    return dt_from, dt_to


def get_patient_timeline(
    *,
    patient_id: uuid.UUID,
    sections: list[str] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = 1,
    page_size: int = 20,
    purpose: str = "care_delivery",
    actor,
    request=None,
) -> dict:
    patient = Patient.objects.filter(id=patient_id).first()
    if patient is None:
        raise NotFound("Patient not found.")

    page = max(1, int(page))
    page_size = min(50, max(1, int(page_size)))
    fetch_limit = page * page_size
    dt_from, dt_to = _date_bounds(date_from, date_to)

    if sections:
        invalid = [s for s in sections if s not in ALL_SECTIONS]
        if invalid:
            raise ValidationError({"sections": f"Invalid sections: {', '.join(invalid)}"})
        for sec in sections:
            if not _has_any_perm(actor, SECTION_PERMISSIONS[sec]):
                raise PermissionDenied(f"You do not have permission to view the '{sec}' section.")
        active_sections = list(dict.fromkeys(sections))
    else:
        active_sections = [sec for sec in ALL_SECTIONS if _has_any_perm(actor, SECTION_PERMISSIONS[sec])]

    items: list[dict] = []

    if "opd" in active_sections:
        qs = OPDEncounter.objects.select_related("visit", "doctor").filter(patient=patient)
        if dt_from:
            qs = qs.filter(created_at__gte=dt_from)
        if dt_to:
            qs = qs.filter(created_at__lte=dt_to)
        for enc in qs.order_by("-created_at")[:fetch_limit]:
            items.append(
                {
                    "id": str(enc.id),
                    "section": "opd",
                    "event_type": "opd_encounter",
                    "timestamp": enc.created_at.isoformat(),
                    "title": f"OPD Encounter ({enc.visit.visit_number})",
                    "status": enc.status,
                    "summary": enc.diagnosis_summary or enc.chief_complaint or "OPD consultation",
                    "actor": enc.doctor.full_name if enc.doctor else "",
                    "metadata": {
                        "visit_number": enc.visit.visit_number,
                        "finalized_at": enc.finalized_at.isoformat() if enc.finalized_at else None,
                    },
                }
            )

    if "ipd" in active_sections:
        qs = IPDAdmission.objects.select_related("admitting_doctor", "current_bed", "current_bed__ward").filter(
            patient=patient
        )
        if dt_from:
            qs = qs.filter(created_at__gte=dt_from)
        if dt_to:
            qs = qs.filter(created_at__lte=dt_to)
        for adm in qs.order_by("-created_at")[:fetch_limit]:
            bed_info = (
                f"{adm.current_bed.ward.name} - {adm.current_bed.bed_number}" if adm.current_bed else "No active bed"
            )
            items.append(
                {
                    "id": str(adm.id),
                    "section": "ipd",
                    "event_type": "ipd_admission",
                    "timestamp": (adm.admitted_at or adm.created_at).isoformat(),
                    "title": f"IPD Admission ({adm.admission_number})",
                    "status": adm.status,
                    "summary": adm.reason_for_admission or bed_info,
                    "actor": adm.admitting_doctor.full_name if adm.admitting_doctor else "",
                    "metadata": {
                        "admission_number": adm.admission_number,
                        "admission_source": adm.admission_source,
                        "current_bed": bed_info,
                    },
                }
            )

    if "discharge" in active_sections:
        qs = Discharge.objects.select_related("admission", "authorized_by").filter(admission__patient=patient)
        if dt_from:
            qs = qs.filter(created_at__gte=dt_from)
        if dt_to:
            qs = qs.filter(created_at__lte=dt_to)
        for dis in qs.order_by("-created_at")[:fetch_limit]:
            items.append(
                {
                    "id": str(dis.id),
                    "section": "discharge",
                    "event_type": "discharge",
                    "timestamp": (dis.discharged_at or dis.created_at).isoformat(),
                    "title": f"Discharge ({dis.admission.admission_number})",
                    "status": dis.status,
                    "summary": dis.summary or "Discharge planned",
                    "actor": (
                        dis.authorized_by.get_full_name() or dis.authorized_by.username
                        if dis.authorized_by
                        else ""
                    ),
                    "metadata": {
                        "clinical_cleared": dis.clinical_cleared,
                        "financial_cleared": dis.financial_cleared,
                    },
                }
            )

    if "billing" in active_sections:
        if _has_any_perm(actor, ("invoices.view",)):
            inv_qs = Invoice.objects.filter(patient=patient)
            if dt_from:
                inv_qs = inv_qs.filter(created_at__gte=dt_from)
            if dt_to:
                inv_qs = inv_qs.filter(created_at__lte=dt_to)
            for inv in inv_qs.order_by("-created_at")[:fetch_limit]:
                items.append(
                    {
                        "id": str(inv.id),
                        "section": "billing",
                        "event_type": "invoice",
                        "timestamp": (inv.posted_at or inv.created_at).isoformat(),
                        "title": f"Invoice {inv.invoice_number or 'DRAFT'}",
                        "status": inv.status,
                        "summary": f"{inv.currency} {inv.net_total:.2f} ({inv.source_type.upper()})",
                        "actor": "",
                        "metadata": {
                            "invoice_number": inv.invoice_number,
                            "grand_total": f"{inv.grand_total:.2f}",
                            "net_total": f"{inv.net_total:.2f}",
                        },
                    }
                )

        if _has_any_perm(actor, ("billing.view",)):
            pay_qs = Payment.objects.select_related("payment_method", "receipt").filter(patient=patient)
            if dt_from:
                pay_qs = pay_qs.filter(received_at__gte=dt_from)
            if dt_to:
                pay_qs = pay_qs.filter(received_at__lte=dt_to)
            for pay in pay_qs.order_by("-received_at")[:fetch_limit]:
                receipt_no = pay.receipt.receipt_number if hasattr(pay, "receipt") else ""
                items.append(
                    {
                        "id": str(pay.id),
                        "section": "billing",
                        "event_type": "payment",
                        "timestamp": pay.received_at.isoformat(),
                        "title": f"Payment {receipt_no or str(pay.id)[:8]}",
                        "status": pay.status,
                        "summary": f"{pay.currency} {pay.amount:.2f} via {pay.payment_method.name}",
                        "actor": "",
                        "metadata": {
                            "receipt_number": receipt_no,
                            "amount": f"{pay.amount:.2f}",
                        },
                    }
                )

    if "documents" in active_sections:
        doc_qs = PatientDocument.objects.select_related("uploaded_by").filter(patient=patient)
        if not _has_any_perm(actor, ("patient_record.view_restricted", "opd.view")):
            doc_qs = doc_qs.filter(sensitivity="standard")
        if dt_from:
            doc_qs = doc_qs.filter(uploaded_at__gte=dt_from)
        if dt_to:
            doc_qs = doc_qs.filter(uploaded_at__lte=dt_to)
        for doc in doc_qs.order_by("-uploaded_at")[:fetch_limit]:
            items.append(
                {
                    "id": str(doc.id),
                    "section": "documents",
                    "event_type": "document",
                    "timestamp": doc.uploaded_at.isoformat(),
                    "title": doc.title,
                    "status": doc.sensitivity,
                    "summary": f"{doc.document_type} · {doc.original_filename}",
                    "actor": doc.uploaded_by.get_full_name() or doc.uploaded_by.username,
                    "metadata": {
                        "document_type": doc.document_type,
                        "download_url": f"/api/v1/patients/{patient.id}/documents/{doc.id}/download/",
                    },
                }
            )

    items.sort(key=lambda x: x["timestamp"], reverse=True)
    total_count = len(items)
    start = (page - 1) * page_size
    end = start + page_size
    paged = items[start:end]

    record_audit_event(
        action="patient_record.timeline_viewed",
        resource_type="patient",
        resource_id=str(patient.id),
        actor=actor,
        request=request,
        changed_fields={
            "sections": active_sections,
            "purpose": (purpose or "care_delivery")[:60],
            "page": page,
        },
    )

    return {
        "patient": {
            "id": str(patient.id),
            "mrn": patient.mrn,
            "legal_name": patient.legal_name,
            "gender": patient.gender,
            "age": patient.age,
            "date_of_birth": patient.date_of_birth.isoformat() if patient.date_of_birth else None,
            "phone": patient.phone,
            "is_active": patient.is_active,
        },
        "permitted_sections": active_sections,
        "page": page,
        "page_size": page_size,
        "total_count": total_count,
        "has_next": end < total_count,
        "results": paged,
    }


@transaction.atomic
def upload_patient_document(
    *,
    patient_id: uuid.UUID,
    title: str,
    document_type: str = "other",
    sensitivity: str = "standard",
    uploaded_file,
    actor,
    request=None,
) -> PatientDocument:
    patient = Patient.objects.filter(id=patient_id).first()
    if patient is None:
        raise NotFound("Patient not found.")

    clean_title = (title or "").strip()
    if not clean_title:
        raise ValidationError({"title": "Document title is required."})

    storage_key, safe_name, content_type, size_bytes = save_private_document(
        patient_id=patient.id,
        uploaded_file=uploaded_file,
    )

    doc = PatientDocument.objects.create(
        patient=patient,
        document_type=document_type or "other",
        title=clean_title,
        storage_key=storage_key,
        original_filename=safe_name,
        content_type=content_type,
        size_bytes=size_bytes,
        sensitivity=sensitivity or "standard",
        uploaded_by=actor,
        created_by=actor,
        updated_by=actor,
    )

    record_audit_event(
        action="patient_record.document_uploaded",
        resource_type="patient_document",
        resource_id=str(doc.id),
        actor=actor,
        request=request,
        changed_fields={"patient_id": str(patient.id), "document_type": doc.document_type},
    )
    return doc


def open_authorized_document(*, patient_id: uuid.UUID, document_id: uuid.UUID, actor, request=None):
    doc = PatientDocument.objects.filter(id=document_id, patient_id=patient_id).first()
    if doc is None:
        raise NotFound("Patient document not found.")

    if doc.sensitivity == "restricted" and not _has_any_perm(actor, ("patient_record.view_restricted", "opd.view")):
        raise PermissionDenied("You do not have permission to download restricted clinical documents.")

    file_handle = open_private_document(doc.storage_key)

    record_audit_event(
        action="patient_record.document_downloaded",
        resource_type="patient_document",
        resource_id=str(doc.id),
        actor=actor,
        request=request,
        changed_fields={"patient_id": str(patient_id), "title": doc.title},
    )
    return doc, file_handle
