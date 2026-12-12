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
        self.pages: list[list[tuple]] = [[]]
        self.y = START_Y

    def _new_page(self):
        self.pages.append([])
        self.y = START_Y

    def add_line(self, text: str, *, x: int = MARGIN_X, size: int = 10, bold: bool = False, step: int = LINE_HEIGHT):
        if self.y < BOTTOM_Y:
            self._new_page()
        font = "F2" if bold else "F1"
        self.pages[-1].append(("text", font, size, x, self.y, text))
        self.y -= step

    def add_divider(self, step: int = 10):
        self.add_line("-" * 92, size=8, step=step)

    def add_text_at(self, text: str, *, x: int, y: int, size: int = 10, bold: bool = False):
        self.pages[-1].append(("text", "F2" if bold else "F1", size, x, y, text))

    def add_rule_at(self, *, x1: int, y1: int, x2: int, y2: int, color=(0.86, 0.90, 0.93), width: float = 0.7):
        self.pages[-1].append(("line", x1, y1, x2, y2, color, width))

    def add_rect_at(self, *, x: int, y: int, width: int, height: int, fill=(0.95, 0.97, 0.98), stroke=None):
        self.pages[-1].append(("rect", x, y, width, height, fill, stroke))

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
            for item in items:
                if item[0] == "text":
                    _, font, size, x, y, text = item
                    stream_lines.append(f"BT /{font} {size} Tf {x} {y} Td ({_pdf_escape(text)}) Tj ET")
                elif item[0] == "text_color":
                    _, font, size, x, y, text, color = item
                    stream_lines.append(
                        f"q {color[0]:.3f} {color[1]:.3f} {color[2]:.3f} rg "
                        f"BT /{font} {size} Tf {x} {y} Td ({_pdf_escape(text)}) Tj ET Q"
                    )
                elif item[0] == "line":
                    _, x1, y1, x2, y2, color, width = item
                    stream_lines.append(
                        f"q {color[0]:.3f} {color[1]:.3f} {color[2]:.3f} RG {width:.2f} w {x1} {y1} m {x2} {y2} l S Q"
                    )
                elif item[0] == "rect":
                    _, x, y, rect_width, rect_height, fill, stroke = item
                    if stroke:
                        stream_lines.append(
                            f"q {fill[0]:.3f} {fill[1]:.3f} {fill[2]:.3f} rg "
                            f"{stroke[0]:.3f} {stroke[1]:.3f} {stroke[2]:.3f} RG 0.7 w "
                            f"{x} {y} {rect_width} {rect_height} re B Q"
                        )
                    else:
                        stream_lines.append(
                            f"q {fill[0]:.3f} {fill[1]:.3f} {fill[2]:.3f} rg {x} {y} {rect_width} {rect_height} re f Q"
                        )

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

    navy = (0.10, 0.19, 0.29)
    teal = (0.07, 0.48, 0.47)
    muted = (0.39, 0.45, 0.51)
    border = (0.86, 0.89, 0.92)
    pale = (0.95, 0.97, 0.98)

    def text(value, x, y, *, size=9, bold=False, color=navy, right=False):
        value = str(value or "-")
        # Helvetica average glyph width is close to 0.52 em; sufficient for right-aligned amounts.
        if right:
            x -= int(len(value) * size * 0.52)
        pdf.add_text_at(value, x=x, y=y, size=size, bold=bold)
        if color != navy:
            # Overlaying color is handled by the builder through text-color commands below.
            pdf.pages[-1][-1] = ("text_color", "F2" if bold else "F1", size, x, y, value, color)

    def info_card(x, y_top, width, heading, lines):
        height = 105
        pdf.add_rect_at(x=x, y=y_top - height, width=width, height=height, fill=(1, 1, 1), stroke=border)
        pdf.add_rect_at(x=x, y=y_top - 23, width=width, height=23, fill=pale)
        text(heading, x + 12, y_top - 16, size=8, bold=True, color=teal)
        y = y_top - 39
        for label, value in lines:
            if value:
                text(f"{label}: {value}"[:76], x + 12, y, size=8)
                y -= 14

    pdf.add_rect_at(x=0, y=824, width=A4_WIDTH, height=18, fill=teal)
    hospital_name = hospital.legal_name or hospital.display_name or "Hospital"
    text(hospital_name[:56], 40, 800, size=15, bold=True)
    details = [v for v in (hospital.address, hospital.phone, hospital.email) if v]
    for index, detail in enumerate(details[:2]):
        text(detail.replace("\n", ", ")[:82], 40, 784 - index * 13, size=8, color=muted)
    if hospital.gstin:
        text(f"GSTIN: {hospital.gstin}", 555, 784, size=8, color=muted, right=True)
    if hospital.pdf_header_text:
        text(hospital.pdf_header_text.replace("\n", " ")[:90], 40, 757, size=8, color=muted)

    text(title, 297, 729, size=14, bold=True, color=teal, right=True)
    receipt_no = payment.receipt.receipt_number if hasattr(payment, "receipt") else str(payment.id)[:12]
    issued = payment.received_at.strftime("%d %b %Y, %I:%M %p")
    pdf.add_rect_at(x=40, y=687, width=515, height=27, fill=pale)
    text(f"Receipt No: {receipt_no}", 52, 697, size=9, bold=True)
    text(f"Date of Issue: {issued}", 330, 697, size=9, bold=True)

    patient = payment.patient
    patient_lines = [("Patient ID", patient.mrn), ("Phone", patient.phone), ("Email", patient.email)]
    if patient.address_line:
        patient_lines.append(("Address", patient.address_line))
    info_card(40, 674, 250, "HOSPITAL / CLINIC INFORMATION", [
        ("Name", hospital_name), ("Address", hospital.address.replace("\n", ", ") if hospital.address else ""),
        ("Phone", hospital.phone), ("Email", hospital.email), ("GSTIN", hospital.gstin),
    ])
    info_card(305, 674, 250, "PATIENT INFORMATION", [("Name", patient.legal_name), *patient_lines])

    allocations = list(payment.allocations.select_related("invoice", "invoice__visit").prefetch_related("invoice__lines").all())
    invoices = list({allocation.invoice_id: allocation.invoice for allocation in allocations}.values())
    receipt_lines = []
    for allocation in allocations:
        invoice = allocation.invoice
        service_date = (
            invoice.visit.visit_date.strftime("%d %b %Y") if invoice.visit_id
            else (invoice.posted_at or invoice.created_at).strftime("%d %b %Y")
        )
        for line in invoice.lines.all():
            receipt_lines.append((
                line.description_snapshot, service_date, line.quantity, line.unit_price,
                line.line_total, invoice.invoice_number or str(invoice.id)[:8],
            ))
    if not receipt_lines:
        receipt_lines.append(("Advance payment / unallocated amount", issued[:11], Decimal("1"), payment.amount, payment.amount, "-"))

    text("Medical Services & Charges", 40, 561, size=11, bold=True)
    text("Invoice charges associated with this payment", 555, 561, size=8, color=muted, right=True)

    def draw_table_header(y):
        pdf.add_rect_at(x=40, y=y - 7, width=515, height=23, fill=navy)
        for label, x in (("No.", 48), ("Description of Service", 75), ("Date", 315), ("Qty.", 391), ("Unit Price", 443), ("Total", 548)):
            text(label, x, y, size=8, bold=True, color=(1, 1, 1), right=(label in ("Qty.", "Unit Price", "Total")))

    def draw_receipt_line(number, item, y):
        description, service_date, quantity, unit_price, total, invoice_no = item
        if number % 2 == 0:
            pdf.add_rect_at(x=40, y=y - 7, width=515, height=20, fill=(0.98, 0.99, 0.995))
        text(f"{number}.", 48, y, size=8)
        text(description[:39], 75, y, size=8)
        text(service_date, 315, y, size=8)
        text(f"{quantity:g}" if isinstance(quantity, Decimal) else quantity, 391, y, size=8, right=True)
        text(f"{payment.currency} {unit_price:.2f}", 443, y, size=8, right=True)
        text(f"{payment.currency} {total:.2f}", 548, y, size=8, bold=True, right=True)
        pdf.add_rule_at(x1=40, y1=y - 8, x2=555, y2=y - 8, color=border, width=0.4)

    y = 536
    draw_table_header(y)
    y -= 25
    for idx, item in enumerate(receipt_lines, start=1):
        if y < 185:
            pdf._new_page()
            text("PAYMENT RECEIPT (CONTINUED)", 40, 797, size=12, bold=True, color=teal)
            y = 758
            draw_table_header(y)
            y -= 25
        draw_receipt_line(idx, item, y)
        y -= 21

    subtotal = sum((invoice.subtotal for invoice in invoices), Decimal("0.00"))
    discounts = sum((invoice.discount_total for invoice in invoices), Decimal("0.00"))
    taxes = sum((invoice.tax_total for invoice in invoices), Decimal("0.00"))
    invoice_total = sum((invoice.net_total for invoice in invoices), Decimal("0.00"))
    outstanding = Decimal("0.00")
    for invoice in invoices:
        paid_total = invoice.payment_allocations.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        outstanding += max(Decimal("0.00"), invoice.net_total - paid_total)

    summary_top = y - 5
    if summary_top < 142:
        pdf._new_page()
        summary_top = 780
    summary_x = 325
    summary_width = 230
    summary_height = 119
    pdf.add_rect_at(x=summary_x, y=summary_top - summary_height, width=summary_width, height=summary_height, fill=(1, 1, 1), stroke=border)
    summary_rows = [
        ("Subtotal", subtotal), ("Discount", -discounts), ("Tax Total", taxes),
        ("Invoice Total", invoice_total), ("Amount Paid", payment.amount),
        ("Outstanding Balance", outstanding),
    ]
    row_y = summary_top - 17
    for index, (label, amount) in enumerate(summary_rows):
        if index == 4:
            pdf.add_rule_at(x1=summary_x + 10, y1=row_y + 7, x2=summary_x + summary_width - 10, y2=row_y + 7, color=border)
        text(label, summary_x + 12, row_y, size=8, bold=(label in ("Amount Paid", "Outstanding Balance")))
        text(f"{payment.currency} {amount:.2f}", summary_x + summary_width - 12, row_y, size=8, bold=(label in ("Amount Paid", "Outstanding Balance")), right=True)
        row_y -= 17

    payment_y = summary_top - summary_height - 27
    if payment_y < 115:
        pdf._new_page()
        text("PAYMENT RECEIPT · PAYMENT DETAILS", 40, 807, size=12, bold=True, color=teal)
        pdf.add_rule_at(x1=40, y1=794, x2=555, y2=794, color=border, width=1)
        payment_y = 790
    text("Payment Information", 40, payment_y, size=10, bold=True, color=teal)
    payment_y -= 17
    payment_rows = [
        ("Payment Method", payment.payment_method.name), ("Reference", payment.external_reference or "-"),
        ("Allocated to invoices", f"{payment.currency} {payment.allocated_amount:.2f}"),
        ("Unallocated / advance", f"{payment.currency} {payment.unallocated_amount:.2f}"),
        ("Payment status", payment.status.replace("_", " ").title()),
        ("Due date", "As per invoice" if outstanding > Decimal("0.00") else "Paid"),
    ]
    for label, value in payment_rows:
        text(f"{label}:", 40, payment_y, size=8, bold=True)
        text(str(value)[:82], 145, payment_y, size=8)
        payment_y -= 14

    if payment.notes:
        payment_y -= 5
        text("Additional Notes", 40, payment_y, size=9, bold=True, color=teal)
        payment_y -= 14
        for note_line in payment.notes.replace("\r", "").split("\n")[:3]:
            text(note_line[:105], 40, payment_y, size=8, color=muted)
            payment_y -= 12
    cashier = payment.received_by.get_full_name() or payment.received_by.username if payment.received_by else "Cashier"
    text(f"Received by: {cashier}", 40, max(58, payment_y - 5), size=8, bold=True)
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
