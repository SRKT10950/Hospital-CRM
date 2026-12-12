"""Pure-Python A4 PDF 1.4 generator for Invoices, Receipts, Advance Vouchers, and Adjustments/Refunds."""
from decimal import Decimal

from django.db.models import Sum

A4_WIDTH = 595
A4_HEIGHT = 842
MARGIN_X = 40
START_Y = 795
BOTTOM_Y = 55
LINE_HEIGHT = 14


def _pdf_escape(text: str) -> str:
    clean = str(text or "").encode("latin-1", "replace").decode("latin-1")
    return clean.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class SimpleA4PdfBuilder:
    """Minimal, dependency-free multi-page A4 PDF 1.4 writer."""

    def __init__(self):
        self.pages: list[list[tuple[str, int, int, int, str]]] = [[]]
        self.y = START_Y

    def _new_page(self):
        self.pages.append([])
        self.y = START_Y

    def add_line(self, text: str, *, x: int = MARGIN_X, size: int = 10, bold: bool = False, step: int = LINE_HEIGHT):
        if self.y < BOTTOM_Y:
            self._new_page()
        font = "F2" if bold else "F1"
        self.pages[-1].append((font, size, x, self.y, text))
        self.y -= step

    def add_divider(self, step: int = 10):
        self.add_line("-" * 92, size=8, step=step)

    def build(self, *, footer_text: str = "") -> bytes:
        total_pages = len(self.pages)
        objects: list[bytes] = []

        # 1: Catalog, 2: Pages, 3: Font Helvetica, 4: Font Helvetica-Bold
        objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
        kids_refs = " ".join(f"{5 + i * 2} 0 R" for i in range(total_pages))
        objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_refs}] /Count {total_pages} >>\nendobj\n".encode())
        objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")
        objects.append(b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n")

        for idx, items in enumerate(self.pages):
            page_obj_num = 5 + idx * 2
            content_obj_num = 6 + idx * 2
            stream_lines = []
            for font, size, x, y, text in items:
                stream_lines.append(f"BT /{font} {size} Tf {x} {y} Td ({_pdf_escape(text)}) Tj ET")

            page_footer = f"Page {idx + 1} of {total_pages}"
            if footer_text:
                page_footer = f"{footer_text[:70]}  |  {page_footer}"
            stream_lines.append(f"BT /F1 8 Tf {MARGIN_X} 28 Td ({_pdf_escape(page_footer)}) Tj ET")

            stream_data = "\n".join(stream_lines).encode("latin-1", "replace")
            page_obj = (
                f"{page_obj_num} 0 obj\n"
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {A4_WIDTH} {A4_HEIGHT}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                f"/Contents {content_obj_num} 0 R >>\nendobj\n"
            ).encode()
            content_obj = (
                f"{content_obj_num} 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode()
                + stream_data
                + b"\nendstream\nendobj\n"
            )
            objects.append(page_obj)
            objects.append(content_obj)

        out = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for obj in objects:
            offsets.append(len(out))
            out.extend(obj)

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode())

        out.extend(
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
        )
        return bytes(out)


def resolve_invoice_document_title(invoice) -> str:
    has_gstin = bool((invoice.hospital.gstin or "").strip())
    if has_gstin and invoice.tax_total > Decimal("0.00"):
        return "TAX INVOICE"
    if has_gstin and invoice.tax_total == Decimal("0.00"):
        return "BILL OF SUPPLY"
    return "PATIENT BILL"


def render_invoice_pdf(invoice, *, reprint: bool = False) -> bytes:
    pdf = SimpleA4PdfBuilder()
    hospital = invoice.hospital
    doc_title = resolve_invoice_document_title(invoice)
    if reprint:
        doc_title = f"{doc_title} (REPRINT)"

    pdf.add_line(hospital.legal_name or hospital.display_name, size=14, bold=True, step=18)
    if hospital.address:
        pdf.add_line(hospital.address, size=9, step=12)
    supplier_meta = f"Phone: {hospital.phone or '-'}  |  Reg: {hospital.registration_number or '-'}  |  GSTIN: {hospital.gstin or 'N/A'}"
    pdf.add_line(supplier_meta, size=9, step=14)
    if hospital.pdf_header_text:
        pdf.add_line(hospital.pdf_header_text, size=9, step=12)

    pdf.add_divider()
    pdf.add_line(doc_title, size=12, bold=True, step=16)
    serial = invoice.invoice_number or f"DRAFT-{str(invoice.id)[:8]}"
    issued_dt = (invoice.posted_at or invoice.created_at).strftime("%Y-%m-%d %H:%M")
    pdf.add_line(f"Document No: {serial}    Date: {issued_dt}    Status: {invoice.status.upper()}", size=10)
    pdf.add_line(
        f"Patient: {invoice.patient.legal_name} (UHID/MRN: {invoice.patient.mrn})    Phone: {invoice.patient.phone or '-'}",
        size=10,
    )
    if invoice.visit:
        pdf.add_line(f"OPD Visit: {invoice.visit.visit_number}", size=9)
    if invoice.doctor:
        pdf.add_line(f"Doctor: {invoice.doctor.full_name} ({invoice.doctor.staff_code})", size=9)
    if invoice.admission_id:
        pdf.add_line(f"IPD Admission ID: {invoice.admission_id}", size=9)

    pdf.add_divider()
    pdf.add_line("Itemized Charges", size=10, bold=True, step=14)
    for idx, line in enumerate(invoice.lines.all(), start=1):
        row = (
            f"{idx}. {line.description_snapshot[:42]} | Qty {line.quantity} x {line.unit_price} "
            f"| Disc {line.discount_amount} | Tax {line.tax_rate_snapshot}% ({line.tax_amount}) "
            f"| Total {invoice.currency} {line.line_total}"
        )
        pdf.add_line(row, size=8, step=12)

    pdf.add_divider()
    paid = invoice.payment_allocations.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    balance = max(Decimal("0.00"), invoice.net_total - paid)
    pdf.add_line(f"Subtotal: {invoice.currency} {invoice.subtotal}", size=10)
    pdf.add_line(f"Discounts: - {invoice.currency} {invoice.discount_total}", size=10)
    pdf.add_line(f"Tax Total: {invoice.currency} {invoice.tax_total}", size=10)
    pdf.add_line(f"Grand Total: {invoice.currency} {invoice.grand_total}", size=11, bold=True)
    if invoice.adjustment_total != Decimal("0.00"):
        pdf.add_line(f"Adjustments (CN/DN): {invoice.currency} {invoice.adjustment_total}", size=10)
    pdf.add_line(
        f"Net Payable: {invoice.currency} {invoice.net_total}  |  Paid: {invoice.currency} {paid:.2f}  |  Balance: {invoice.currency} {balance:.2f}",
        size=10,
        bold=True,
    )

    pdf.add_line("", size=8, step=16)
    signatory = (
        invoice.posted_by.get_full_name() or invoice.posted_by.username
        if invoice.posted_by
        else "Authorized Signatory"
    )
    pdf.add_line(f"Authorized Signatory: {signatory}", size=9, bold=True)
    return pdf.build(footer_text=hospital.pdf_footer_text)


def render_payment_receipt_pdf(payment, *, advance_voucher: bool = False, reprint: bool = False) -> bytes:
    pdf = SimpleA4PdfBuilder()
    hospital = payment.hospital
    if advance_voucher and payment.unallocated_amount > Decimal("0.00"):
        title = "ADVANCE RECEIPT VOUCHER"
    else:
        title = "PAYMENT RECEIPT"
    if reprint:
        title = f"{title} (REPRINT)"

    pdf.add_line(hospital.legal_name or hospital.display_name, size=14, bold=True, step=18)
    pdf.add_line(f"GSTIN: {hospital.gstin or 'N/A'}  |  Phone: {hospital.phone or '-'}", size=9)
    pdf.add_divider()
    pdf.add_line(title, size=12, bold=True, step=16)
    receipt_no = payment.receipt.receipt_number if hasattr(payment, "receipt") else str(payment.id)[:12]
    pdf.add_line(f"Receipt No: {receipt_no}    Date: {payment.received_at.strftime('%Y-%m-%d %H:%M')}", size=10)
    pdf.add_line(f"Patient: {payment.patient.legal_name} (UHID/MRN: {payment.patient.mrn})", size=10)
    pdf.add_line(
        f"Method: {payment.payment_method.name}    Ref: {payment.external_reference or '-'}    Status: {payment.status.upper()}",
        size=10,
    )
    pdf.add_line(f"Amount Received: {payment.currency} {payment.amount}", size=11, bold=True)
    pdf.add_line(
        f"Allocated: {payment.currency} {payment.allocated_amount}  |  Unallocated: {payment.currency} {payment.unallocated_amount}",
        size=10,
    )

    allocs = list(payment.allocations.select_related("invoice").all())
    if allocs:
        pdf.add_divider()
        pdf.add_line("Invoice Allocations", size=10, bold=True)
        for alloc in allocs:
            inv_no = alloc.invoice.invoice_number or str(alloc.invoice_id)[:8]
            pdf.add_line(f"- Invoice {inv_no}: {payment.currency} {alloc.amount}", size=9)

    pdf.add_line("", size=8, step=16)
    cashier = payment.received_by.get_full_name() or payment.received_by.username if payment.received_by else "Cashier"
    pdf.add_line(f"Authorized Signatory: {cashier}", size=9, bold=True)
    return pdf.build(footer_text=hospital.pdf_footer_text)


def render_adjustment_pdf(adjustment, *, reprint: bool = False) -> bytes:
    pdf = SimpleA4PdfBuilder()
    invoice = adjustment.invoice
    hospital = invoice.hospital
    title = "CREDIT NOTE" if adjustment.adjustment_type == "credit_note" else "DEBIT NOTE"
    if reprint:
        title = f"{title} (REPRINT)"

    pdf.add_line(hospital.legal_name or hospital.display_name, size=14, bold=True, step=18)
    pdf.add_line(f"GSTIN: {hospital.gstin or 'N/A'}  |  Phone: {hospital.phone or '-'}", size=9)
    pdf.add_divider()
    pdf.add_line(title, size=12, bold=True, step=16)
    pdf.add_line(
        f"Document No: {adjustment.adjustment_number}    Against Invoice: {invoice.invoice_number or invoice.id}",
        size=10,
    )
    pdf.add_line(f"Patient: {invoice.patient.legal_name} (UHID/MRN: {invoice.patient.mrn})", size=10)
    pdf.add_line(f"Amount: {invoice.currency} {adjustment.amount}    Issued: {adjustment.issued_at.strftime('%Y-%m-%d %H:%M')}", size=10, bold=True)
    pdf.add_line(f"Reason: {adjustment.reason}", size=10)
    issuer = adjustment.issued_by.get_full_name() or adjustment.issued_by.username if adjustment.issued_by else "Authorized"
    pdf.add_line(f"Authorized Signatory: {issuer}", size=9, bold=True)
    return pdf.build(footer_text=hospital.pdf_footer_text)


def render_refund_pdf(refund, *, reprint: bool = False) -> bytes:
    pdf = SimpleA4PdfBuilder()
    payment = refund.payment
    hospital = payment.hospital
    title = "REFUND VOUCHER" if not reprint else "REFUND VOUCHER (REPRINT)"

    pdf.add_line(hospital.legal_name or hospital.display_name, size=14, bold=True, step=18)
    pdf.add_divider()
    pdf.add_line(title, size=12, bold=True, step=16)
    pdf.add_line(f"Refund No: {refund.refund_number}    Status: {refund.status.upper()}", size=10)
    pdf.add_line(f"Patient: {payment.patient.legal_name} (UHID/MRN: {payment.patient.mrn})", size=10)
    pdf.add_line(f"Amount: {payment.currency} {refund.amount}", size=11, bold=True)
    pdf.add_line(f"Reason: {refund.reason}", size=10)
    approver = refund.approved_by.get_full_name() or refund.approved_by.username if refund.approved_by else "Pending"
    pdf.add_line(f"Approved By: {approver}", size=9, bold=True)
    return pdf.build(footer_text=hospital.pdf_footer_text)
