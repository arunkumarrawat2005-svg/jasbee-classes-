import datetime

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from .forms import AttendanceFilterForm, MonthlyReportForm
from .models import AttendanceRecord
from .utils import exports


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@staff_member_required(login_url="login")
def dashboard(request):
    from core.models import Student

    today = timezone.now().date()
    total_students = Student.objects.filter(is_active=True).count()
    present_today = AttendanceRecord.objects.filter(date=today, status=AttendanceRecord.PRESENT).count()
    absent_today = AttendanceRecord.objects.filter(date=today, status=AttendanceRecord.ABSENT).count()
    not_marked_today = max(total_students - present_today - absent_today, 0)
    attendance_pct = round((present_today / total_students) * 100, 1) if total_students else 0

    return render(request, "attendance/dashboard.html", {
        "total_students": total_students,
        "present_today": present_today,
        "absent_today": absent_today,
        "not_marked_today": not_marked_today,
        "attendance_pct": attendance_pct,
        "today": today,
    })


# ---------------------------------------------------------------------------
# Daily marking — Mark Present / Mark Absent / Bulk Attendance
# ---------------------------------------------------------------------------

@staff_member_required(login_url="login")
def mark_attendance(request):
    from core.models import Student

    date_str = request.GET.get("date") or request.POST.get("date")
    if date_str:
        try:
            target_date = datetime.datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            target_date = timezone.now().date()
    else:
        target_date = timezone.now().date()

    students = Student.objects.filter(is_active=True).select_related("seat_assignment__seat").order_by("name")
    existing = {r.student_id: r.status for r in AttendanceRecord.objects.filter(date=target_date)}

    if request.method == "POST":
        bulk_action = request.POST.get("bulk_action", "")
        saved = 0
        with transaction.atomic():
            for student in students:
                if bulk_action == "all_present":
                    status = AttendanceRecord.PRESENT
                elif bulk_action == "all_absent":
                    status = AttendanceRecord.ABSENT
                else:
                    status = request.POST.get(f"status_{student.pk}", "")
                if status not in (AttendanceRecord.PRESENT, AttendanceRecord.ABSENT):
                    continue
                AttendanceRecord.objects.update_or_create(
                    student=student, date=target_date,
                    defaults={"status": status, "marked_by": request.user},
                )
                saved += 1
        messages.success(request, f"Attendance saved for {saved} student(s) on {target_date:%d %b %Y}.")
        return redirect(f"{reverse('attendance:mark')}?date={target_date.isoformat()}")

    rows = [{"student": s, "status": existing.get(s.pk, "")} for s in students]
    return render(request, "attendance/mark.html", {"rows": rows, "target_date": target_date})


# ---------------------------------------------------------------------------
# Attendance log — searchable, filterable, sortable
# ---------------------------------------------------------------------------

def _filtered_records(request):
    form = AttendanceFilterForm(request.GET or None)
    records = AttendanceRecord.objects.select_related("student", "student__seat_assignment")

    q = form.data.get("q", "") if form.is_bound else ""
    course = form.data.get("course", "") if form.is_bound else ""
    batch = form.data.get("batch", "") if form.is_bound else ""
    status = form.data.get("status", "") if form.is_bound else ""
    date_from = form.data.get("date_from", "") if form.is_bound else ""
    date_to = form.data.get("date_to", "") if form.is_bound else ""

    if q:
        records = records.filter(Q(student__name__icontains=q) | Q(student__student_id__icontains=q))
    if course:
        records = records.filter(student__seat_assignment__course__icontains=course)
    if batch:
        records = records.filter(student__seat_assignment__batch__icontains=batch)
    if status:
        records = records.filter(status=status)

    show_all = request.GET.get("all") == "1"
    if date_from:
        records = records.filter(date__gte=date_from)
    elif not show_all:
        # No date range given and "show all" wasn't requested — default to
        # the current month so this log stays fast and usable without
        # needing pagination back (Item 1 removed pagination site-wide).
        today = timezone.now().date()
        records = records.filter(date__gte=today.replace(day=1))
    if date_to:
        records = records.filter(date__lte=date_to)

    sort = request.GET.get("sort", "-date")
    sort_fields = {
        "date": "date", "student": "student__name", "status": "status",
        "course": "student__seat_assignment__course", "batch": "student__seat_assignment__batch",
    }
    base = sort.lstrip("-")
    if base in sort_fields:
        field = sort_fields[base]
        records = records.order_by(f"-{field}" if sort.startswith("-") else field)

    return records, form, sort, show_all


@staff_member_required(login_url="login")
def attendance_list(request):
    records, form, sort, show_all = _filtered_records(request)
    return render(request, "attendance/list.html", {
        "records": records, "form": form, "sort": sort, "show_all": show_all,
    })


@staff_member_required(login_url="login")
def export_list(request, fmt):
    records, _form, _sort, _show_all = _filtered_records(request)
    if fmt == "csv":
        content = exports.records_to_csv(records)
        resp = HttpResponse(content, content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="attendance_log.csv"'
    elif fmt == "excel":
        content = exports.records_to_excel(records)
        resp = HttpResponse(content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = 'attachment; filename="attendance_log.xlsx"'
    elif fmt == "pdf":
        content = exports.records_to_pdf(records)
        resp = HttpResponse(content, content_type="application/pdf")
        resp["Content-Disposition"] = 'attachment; filename="attendance_log.pdf"'
    else:
        messages.error(request, "Unknown export format.")
        return redirect("attendance:list")
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


# ---------------------------------------------------------------------------
# Monthly report — per-student Present/Absent/% for a chosen month
# ---------------------------------------------------------------------------

def _monthly_rows(request):
    from core.models import Student

    form = MonthlyReportForm(request.GET or None)
    course = form.data.get("course", "") if form.is_bound else ""
    batch = form.data.get("batch", "") if form.is_bound else ""

    if form.is_valid() and form.cleaned_data.get("month"):
        month_start = form.cleaned_data["month"]
    else:
        today = timezone.now().date()
        month_start = today.replace(day=1)
    next_month = (month_start.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)

    students = Student.objects.filter(is_active=True).select_related("seat_assignment__seat")
    if course:
        students = students.filter(seat_assignment__course__icontains=course)
    if batch:
        students = students.filter(seat_assignment__batch__icontains=batch)

    records = AttendanceRecord.objects.filter(
        date__gte=month_start, date__lt=next_month, student__in=students
    ).select_related("student")

    per_student = {}
    for r in records:
        stats = per_student.setdefault(r.student_id, {"present": 0, "absent": 0})
        if r.status == AttendanceRecord.PRESENT:
            stats["present"] += 1
        else:
            stats["absent"] += 1

    rows = []
    for s in students:
        stats = per_student.get(s.pk, {"present": 0, "absent": 0})
        total_marked = stats["present"] + stats["absent"]
        pct = round((stats["present"] / total_marked) * 100, 1) if total_marked else None
        rows.append({
            "student": s, "present": stats["present"], "absent": stats["absent"],
            "total_marked": total_marked, "percentage": pct,
        })

    sort = request.GET.get("sort", "")
    sort_key = sort.lstrip("-")
    reverse_sort = sort.startswith("-")
    if sort_key == "name":
        rows.sort(key=lambda r: r["student"].name, reverse=reverse_sort)
    elif sort_key == "percentage":
        rows.sort(key=lambda r: (r["percentage"] is None, r["percentage"] or 0), reverse=reverse_sort)
    elif sort_key == "present":
        rows.sort(key=lambda r: r["present"], reverse=reverse_sort)
    elif sort_key == "absent":
        rows.sort(key=lambda r: r["absent"], reverse=reverse_sort)

    return rows, form, month_start, sort


@staff_member_required(login_url="login")
def monthly_report(request):
    rows, form, month_start, sort = _monthly_rows(request)
    return render(request, "attendance/monthly_report.html", {
        "rows": rows, "form": form, "month_start": month_start, "sort": sort,
    })


@staff_member_required(login_url="login")
def export_monthly(request, fmt):
    rows, _form, month_start, _sort = _monthly_rows(request)
    if fmt == "csv":
        content = exports.monthly_to_csv(rows, month_start)
        resp = HttpResponse(content, content_type="text/csv")
        resp["Content-Disposition"] = f'attachment; filename="attendance_{month_start:%Y-%m}.csv"'
    elif fmt == "excel":
        content = exports.monthly_to_excel(rows, month_start)
        resp = HttpResponse(content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = f'attachment; filename="attendance_{month_start:%Y-%m}.xlsx"'
    elif fmt == "pdf":
        content = exports.monthly_to_pdf(rows, month_start)
        resp = HttpResponse(content, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="attendance_{month_start:%Y-%m}.pdf"'
    else:
        messages.error(request, "Unknown export format.")
        return redirect("attendance:monthly_report")
    resp["X-Content-Type-Options"] = "nosniff"
    return resp
