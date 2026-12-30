import io
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.security_utils import sanitize_spreadsheet_cell
from .forms import AssignSeatForm
from .models import Seat, SeatAssignment

MAX_SEAT_IMPORT_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_SEAT_IMPORT_ROWS = 5000


@staff_member_required(login_url="login")
def seat_map(request):
    seats = Seat.objects.select_related("assignment", "assignment__student").all()

    total_seats = seats.count()
    occupied_seats = sum(1 for s in seats if s.is_occupied)
    available_seats = total_seats - occupied_seats
    occupancy_pct = round((occupied_seats / total_seats) * 100, 1) if total_seats else 0

    max_row = max((s.row for s in seats), default=1)
    max_col = max((s.col for s in seats), default=1)
    occupancy_filter = request.GET.get("filter", "")

    context = {
        "seats": seats,
        "max_row": max_row,
        "max_col": max_col,
        "total_seats": total_seats,
        "occupied_seats": occupied_seats,
        "available_seats": available_seats,
        "occupancy_pct": occupancy_pct,
        "occupancy_filter": occupancy_filter,
    }
    return render(request, "seating/seat_map.html", context)


@staff_member_required(login_url="login")
def assign_seat(request, seat_id):
    seat = get_object_or_404(Seat, pk=seat_id)

    if seat.is_occupied:
        messages.error(request, f"Seat {seat.seat_number} is already occupied.")
        return redirect("seat_map")

    if request.method == "POST":
        form = AssignSeatForm(request.POST)
        if form.is_valid():
            student = form.cleaned_data["student"]
            with transaction.atomic():
                # Reassignment: Free previous seat if student was assigned elsewhere
                SeatAssignment.objects.filter(student=student).delete()
                SeatAssignment.objects.create(
                    seat=seat,
                    student=student,
                    course=form.cleaned_data["course"],
                    batch=form.cleaned_data["batch"],
                    assigned_by=request.user,
                )
            messages.success(request, f"Assigned {student.name} to Seat {seat.seat_number}.")
            return redirect("seat_map")
    else:
        form = AssignSeatForm()

    return render(request, "seating/assign_seat.html", {"form": form, "seat": seat})


@staff_member_required(login_url="login")
@require_POST
def unassign_seat(request, seat_id):
    seat = get_object_or_404(Seat, pk=seat_id)
    assignment = getattr(seat, "assignment", None)
    if assignment:
        student_name = assignment.student.name
        assignment.delete()
        messages.success(request, f"Freed Seat {seat.seat_number} (was assigned to {student_name}).")
    return redirect("seat_map")


@staff_member_required(login_url="login")
def seat_plan_export(request):
    """Exports current seating layout and student assignments as Excel spreadsheet."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Seating Plan"

    headers = ["Seat Number", "Grid Row", "Grid Column", "Status", "Student Name", "Student ID", "Course", "Batch"]
    ws.append(headers)

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    seats = Seat.objects.select_related("assignment", "assignment__student").order_by("seat_number")
    for s in seats:
        if s.is_occupied:
            a = s.assignment
            ws.append([
                s.seat_number, s.row, s.col, "Occupied",
                sanitize_spreadsheet_cell(a.student.name),
                sanitize_spreadsheet_cell(a.student.student_id),
                sanitize_spreadsheet_cell(a.course),
                sanitize_spreadsheet_cell(a.batch),
            ])
        else:
            ws.append([s.seat_number, s.row, s.col, "Available", "", "", "", ""])

    for col_cells in ws.columns:
        length = max((len(str(c.value or "")) for c in col_cells), default=10)
        ws.column_dimensions[col_cells[0].column_letter].width = min(max(length + 3, 12), 40)

    buf = io.BytesIO()
    wb.save(buf)
    response = HttpResponse(
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="jasbee_seating_plan.xlsx"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@staff_member_required(login_url="login")
def seat_plan_import(request):
    """
    Imports and updates seat grid layout from an uploaded Excel file.
    Preserves all existing student assignments while validating coordinates and uniqueness.
    """
    if request.method == "POST" and request.FILES.get("excel_file"):
        uploaded = request.FILES["excel_file"]
        if not uploaded.name.lower().endswith(".xlsx"):
            messages.error(request, "Please upload a valid Excel (.xlsx) file.")
            return redirect("seat_plan_import")
        if uploaded.size > MAX_SEAT_IMPORT_BYTES:
            messages.error(request, "Uploaded file exceeds the 5 MB limit.")
            return redirect("seat_plan_import")

        try:
            wb = openpyxl.load_workbook(uploaded, data_only=True, read_only=True)
            ws = wb.active

            rows = list(ws.iter_rows(values_only=True))
            if not rows or len(rows) < 2:
                messages.error(request, "Uploaded spreadsheet is empty or missing data rows.")
                return redirect("seat_plan_import")
            if len(rows) > MAX_SEAT_IMPORT_ROWS + 1:
                messages.error(request, f"Spreadsheet exceeds maximum allowed rows ({MAX_SEAT_IMPORT_ROWS}).")
                return redirect("seat_plan_import")

            # Validate header
            header = [str(c or "").strip().lower() for c in rows[0]]
            seat_col_idx = 0
            row_col_idx = 1
            col_col_idx = 2

            for idx, h in enumerate(header):
                if "seat" in h:
                    seat_col_idx = idx
                elif "row" in h:
                    row_col_idx = idx
                elif "col" in h:
                    col_col_idx = idx

            imported_seats = []
            seen_numbers = set()

            for r_idx, row in enumerate(rows[1:], start=2):
                if not row or row[seat_col_idx] is None:
                    continue
                try:
                    s_num = int(row[seat_col_idx])
                    r_num = int(row[row_col_idx])
                    c_num = int(row[col_col_idx])
                except (ValueError, TypeError, IndexError):
                    messages.error(request, f"Invalid number format in row {r_idx}. Please ensure Seat Number, Row, and Col are integers.")
                    return redirect("seat_plan_import")

                if s_num in seen_numbers:
                    messages.error(request, f"Duplicate seat number {s_num} found in row {r_idx}.")
                    return redirect("seat_plan_import")
                seen_numbers.add(s_num)

                imported_seats.append({"seat_number": s_num, "row": r_num, "col": c_num})

            with transaction.atomic():
                updated_count = 0
                created_count = 0
                for item in imported_seats:
                    seat_obj, created = Seat.objects.update_or_create(
                        seat_number=item["seat_number"],
                        defaults={"row": item["row"], "col": item["col"]},
                    )
                    if created:
                        created_count += 1
                    else:
                        updated_count += 1

            messages.success(request, f"Seating plan imported successfully: {created_count} new seats added, {updated_count} existing seats updated. All student assignments were preserved.")
            return redirect("seat_map")

        except Exception as exc:
            messages.error(request, f"Failed to import seating plan: {exc}")
            return redirect("seat_plan_import")

    return render(request, "seating/seat_plan_import.html")
