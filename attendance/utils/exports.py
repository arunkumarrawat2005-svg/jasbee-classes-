"""
Export helpers for the attendance module — mirrors the style already used
in core/reports.py (same libraries: openpyxl + reportlab). Applies formula
injection neutralization (CSV/XLSX) and XML escaping (ReportLab PDF).
"""
import csv
import io
import os

from django.conf import settings

from core.security_utils import is_path_within, safe_xml_text, sanitize_spreadsheet_cell


def _logo_path():
    static_img_dir = os.path.join(settings.BASE_DIR, "core", "static", "core", "img")
    path = os.path.join(static_img_dir, "logo.jpg")
    if is_path_within(path, static_img_dir) and os.path.isfile(path):
        return path
    return None


def records_to_csv(records):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Date", "Student", "Student ID", "Course", "Batch", "Status"])
    for r in records:
        writer.writerow([
            r.date.isoformat(),
            sanitize_spreadsheet_cell(r.student.name),
            sanitize_spreadsheet_cell(r.student.student_id),
            sanitize_spreadsheet_cell(r.course),
            sanitize_spreadsheet_cell(r.batch),
            sanitize_spreadsheet_cell(r.get_status_display()),
        ])
    return buffer.getvalue()


def records_to_excel(records):
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance"
    headers = ["Date", "Student", "Student ID", "Course", "Batch", "Status"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for r in records:
        ws.append([
            r.date.isoformat(),
            sanitize_spreadsheet_cell(r.student.name),
            sanitize_spreadsheet_cell(r.student.student_id),
            sanitize_spreadsheet_cell(r.course),
            sanitize_spreadsheet_cell(r.batch),
            sanitize_spreadsheet_cell(r.get_status_display()),
        ])
    for col_cells in ws.columns:
        length = max((len(str(c.value)) for c in col_cells if c.value is not None), default=10)
        ws.column_dimensions[col_cells[0].column_letter].width = min(max(length + 2, 10), 40)

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def records_to_pdf(records, title="Attendance Report"):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title=safe_xml_text(title))
    styles = getSampleStyleSheet()
    elements = []
    logo_path = _logo_path()
    if logo_path:
        elements.append(Image(logo_path, width=18 * mm, height=18 * mm))
        elements.append(Spacer(1, 3 * mm))
    elements += [Paragraph(safe_xml_text(title), styles["Title"]), Spacer(1, 6 * mm)]

    data = [["Date", "Student", "Student ID", "Course", "Batch", "Status"]]
    for r in records:
        data.append([
            r.date.isoformat(), r.student.name, r.student.student_id,
            r.course, r.batch, r.get_status_display(),
        ])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f4f6")]),
    ]))
    elements.append(table)
    doc.build(elements)
    return buffer.getvalue()


def monthly_to_csv(rows, month_start):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Student", "Student ID", "Present", "Absent", "Attendance %"])
    for row in rows:
        writer.writerow([
            sanitize_spreadsheet_cell(row["student"].name),
            sanitize_spreadsheet_cell(row["student"].student_id),
            row["present"],
            row["absent"],
            "" if row["percentage"] is None else row["percentage"],
        ])
    return buffer.getvalue()


def monthly_to_excel(rows, month_start):
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = f"Attendance {month_start:%b %Y}"
    ws.append(["Student", "Student ID", "Present", "Absent", "Attendance %"])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append([
            sanitize_spreadsheet_cell(row["student"].name),
            sanitize_spreadsheet_cell(row["student"].student_id),
            row["present"],
            row["absent"],
            "" if row["percentage"] is None else row["percentage"],
        ])
    for col_cells in ws.columns:
        length = max((len(str(c.value)) for c in col_cells if c.value is not None), default=10)
        ws.column_dimensions[col_cells[0].column_letter].width = min(max(length + 2, 10), 40)

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def monthly_to_pdf(rows, month_start):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    title = f"Monthly Attendance Report — {month_start:%B %Y}"
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title=safe_xml_text(title))
    styles = getSampleStyleSheet()
    elements = []
    logo_path = _logo_path()
    if logo_path:
        elements.append(Image(logo_path, width=18 * mm, height=18 * mm))
        elements.append(Spacer(1, 3 * mm))
    elements += [Paragraph(safe_xml_text(title), styles["Title"]), Spacer(1, 6 * mm)]

    data = [["Student", "Student ID", "Present", "Absent", "Attendance %"]]
    for row in rows:
        data.append([
            row["student"].name, row["student"].student_id, str(row["present"]), str(row["absent"]),
            "—" if row["percentage"] is None else f"{row['percentage']}%",
        ])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f4f6")]),
    ]))
    elements.append(table)
    doc.build(elements)
    return buffer.getvalue()
