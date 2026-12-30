"""
Report rendering helpers — Excel/PDF export of payment lists, printable
receipt PDFs, and the summary data used by both the on-screen balance
sheet and the automated email reports (core/management/commands/
send_payment_reports.py). Kept separate from views.py/the command so
both can import the same logic without duplicating it.
"""

import io
import os

from django.conf import settings
from django.db.models import Sum

from .security_utils import is_path_within, safe_xml_text, sanitize_spreadsheet_cell


def _logo_path():
    """Safe path to the custom uploaded logo or default JASBEE logo for embedding in PDFs."""
    try:
        from .models import SystemSetting
        setting = SystemSetting.get_solo()
        if setting.logo:
            candidate = setting.logo.path
            if is_path_within(candidate, settings.MEDIA_ROOT) and os.path.isfile(candidate):
                return candidate
    except Exception:
        pass
    static_img_dir = os.path.join(settings.BASE_DIR, "core", "static", "core", "img")
    path = os.path.join(static_img_dir, "logo.jpg")
    if is_path_within(path, static_img_dir) and os.path.isfile(path):
        return path
    return None


def payments_to_excel(payments, range_key):
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Payments"
    headers = ["Date", "Student", "Student ID", "Seat", "Amount", "Method", "Reference"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for p in payments:
        ws.append([
            p.payment_date.isoformat(),
            sanitize_spreadsheet_cell(p.student.name),
            sanitize_spreadsheet_cell(p.student.student_id),
            sanitize_spreadsheet_cell(p.student.current_seat_number),
            float(p.amount),
            sanitize_spreadsheet_cell(p.get_method_display()),
            sanitize_spreadsheet_cell(p.reference_note),
        ])
    for col_cells in ws.columns:
        length = max((len(str(c.value)) for c in col_cells if c.value is not None), default=10)
        ws.column_dimensions[col_cells[0].column_letter].width = min(max(length + 2, 10), 40)

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def payments_to_pdf(payments, range_key):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from .models import SystemSetting

    setting = SystemSetting.get_solo()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title=f"{safe_xml_text(setting.institute_name)} — Payment Report")
    styles = getSampleStyleSheet()
    elements = []
    logo_path = _logo_path()
    if logo_path:
        elements.append(Image(logo_path, width=18 * mm, height=18 * mm))
        elements.append(Spacer(1, 3 * mm))
    elements += [
        Paragraph(f"{safe_xml_text(setting.institute_name)} — Payment Report", styles["Title"]),
        Paragraph(f"Range: {safe_xml_text(range_key.replace('_', ' ').title())}", styles["Normal"]),
        Spacer(1, 8 * mm),
    ]

    data = [["Date", "Student", "Seat", "Amount", "Method"]]
    total = 0
    for p in payments:
        data.append([str(p.payment_date), p.student.name, p.student.current_seat_number, f"Rs. {p.amount}", p.get_method_display()])
        total += p.amount
    data.append(["", "", "", f"Rs. {total}", "Total"])

    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0d3b66")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#f2f2f2")]),
    ]))
    elements.append(table)
    doc.build(elements)
    return buffer.getvalue()


def render_receipt_pdf(payment):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A5
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from .models import SystemSetting

    setting = SystemSetting.get_solo()
    buffer = io.BytesIO()
    receipt_no = payment.receipt_number or f"REC-{payment.pk:04d}"
    doc = SimpleDocTemplate(buffer, pagesize=A5, title=f"Receipt {safe_xml_text(receipt_no)}")
    styles = getSampleStyleSheet()
    student = payment.student
    elements = []
    logo_path = _logo_path()
    if logo_path:
        logo_img = Image(logo_path, width=16 * mm, height=16 * mm)
        logo_img.hAlign = "CENTER"
        elements.append(logo_img)
    elements += [
        Paragraph(safe_xml_text(setting.institute_name), styles["Title"]),
        Paragraph(safe_xml_text(setting.tagline or "Payment Receipt"), styles["Heading2"]),
        Spacer(1, 4 * mm),
        Paragraph(f"Receipt #: {safe_xml_text(receipt_no)} | Date: {payment.payment_date:%d %b %Y}", styles["Normal"]),
        Spacer(1, 2 * mm),
        Paragraph(
            f"Student: <b>{safe_xml_text(student.name)}</b> ({safe_xml_text(student.student_id)}) — {safe_xml_text(student.current_seat_number)}",
            styles["Normal"],
        ),
        Spacer(1, 4 * mm),
    ]
    total_fee_val = student.total_fee_amount() or student.default_monthly_fee
    data = [
        ["Amount Paid", f"Rs. {payment.amount}"],
        ["Payment Mode", payment.get_method_display()],
        ["Reference / Note", payment.reference_note or "—"],
        ["Allocated Period", str(payment.fee_cycle) if payment.fee_cycle else "Auto-allocated"],
        ["Standard Monthly Fee", f"Rs. {total_fee_val}"],
        ["Total Paid Across Account", f"Rs. {student.total_paid()}"],
        ["Remaining Outstanding Balance", f"Rs. {student.total_outstanding_due()}"],
    ]
    table = Table(data, colWidths=[60 * mm, 60 * mm])
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
    ]))
    elements.append(table)
    doc.build(elements)
    return buffer.getvalue()


def build_report_summary(start=None, end=None):
    """Aggregate figures for the given date range (None/None = all time),
    used for both the on-screen balance sheet and the emailed reports."""
    from .models import DueAdjustment, Payment, Student

    payments = Payment.objects.all()
    if start and end:
        payments = payments.filter(payment_date__gte=start, payment_date__lte=end)
    total_collected = payments.aggregate(total=Sum("amount"))["total"] or 0

    active_students = Student.objects.filter(is_active=True)
    fully_paid = [s for s in active_students if s.is_fully_paid() and not s.is_fee_due()]
    due_students = [s for s in active_students if not s.is_fully_paid() or s.is_fee_due()]
    total_outstanding = sum((s.amount_due() for s in due_students), start=0)

    waived_qs = DueAdjustment.objects.all()
    if start and end:
        waived_qs = waived_qs.filter(adjusted_at__date__gte=start, adjusted_at__date__lte=end)
    total_waived = waived_qs.aggregate(total=Sum("amount"))["total"] or 0
    due_cancelled_count = waived_qs.values("student").distinct().count()

    return {
        "start": start,
        "end": end,
        "total_collected": total_collected,
        "payment_count": payments.count(),
        "fully_paid_count": len(fully_paid),
        "due_count": len(due_students),
        "total_outstanding": total_outstanding,
        "total_waived": total_waived,
        "due_cancelled_count": due_cancelled_count,
    }
