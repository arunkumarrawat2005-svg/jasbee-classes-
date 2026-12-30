import calendar
import csv
import datetime
from decimal import Decimal

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import permission_required
from django.core.cache import cache
from django.core.management import call_command
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F, Q, Sum
from django.http import HttpResponse, Http404, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from backup_restore.permissions import superuser_required
from .security_utils import safe_attachment_filename, sanitize_spreadsheet_cell

from .forms import (
    BalanceSheetFilterForm, DueAdjustmentForm, FeeCycleForm,
    PaymentForm, PaymentSearchForm, ReminderConfigForm, ReminderRuleForm,
    StudentForm, StudentSearchForm, SystemSettingForm,
)
from .models import (
    DueAdjustment, FeeCycle, Payment, ReminderConfiguration, ReminderHistory,
    ReminderRule, ReportLog, Student, SystemSetting, compute_cycle_dates
)
from .reminders import process_all_reminders
from .reports import render_receipt_pdf, payments_to_excel, payments_to_pdf

PAGE_SIZE = 25


def _paginate(request, queryset, page_size=PAGE_SIZE):
    """
    Pagination wrapper supporting single-page full view or standard pagination.
    """
    count = len(queryset) if isinstance(queryset, (list, tuple)) else queryset.count()
    paginator = Paginator(queryset, max(count, 1))
    return paginator.get_page(1)


def _date_range_for(range_key, custom_from=None, custom_to=None):
    today = timezone.now().date()
    if range_key == "last_month":
        first_of_this_month = today.replace(day=1)
        last_month_end = first_of_this_month - datetime.timedelta(days=1)
        start = last_month_end.replace(day=1)
        end = last_month_end
    elif range_key == "this_year":
        start = today.replace(month=1, day=1)
        end = today
    elif range_key == "all_time":
        start, end = None, None
    elif range_key == "custom" and custom_from and custom_to:
        start, end = custom_from, custom_to
    else:  # this_month (default)
        start = today.replace(day=1)
        last_day = calendar.monthrange(today.year, today.month)[1]
        end = today.replace(day=last_day)
    return start, end


# ---------------------------------------------------------------------------
# 1. Dashboard
# ---------------------------------------------------------------------------

@staff_member_required(login_url="login")
def dashboard(request):
    today = timezone.now().date()
    active_students = Student.objects.filter(is_active=True).prefetch_related("fee_cycles", "payments")
    total_students = active_students.count()

    # Financial Dues Calculation
    students_with_dues = [s for s in active_students if s.total_outstanding_due() > 0]
    total_current_due = sum((s.current_cycle_due() for s in active_students), Decimal("0.00"))
    total_previous_due = sum((s.previous_outstanding_due() for s in active_students), Decimal("0.00"))
    total_outstanding = total_current_due + total_previous_due

    # Overdue & Upcoming Renewals
    overdue_students_count = sum(1 for s in active_students if s.payment_status == Student.OVERDUE)
    upcoming_limit = today + datetime.timedelta(days=7)
    upcoming_renewals_count = FeeCycle.objects.filter(
        student__is_active=True,
        is_deleted=False,
        cycle_end__gte=today,
        cycle_end__lte=upcoming_limit,
    ).count()

    # Collections
    this_month_start = today.replace(day=1)
    this_month_total = Payment.objects.filter(payment_date__gte=this_month_start).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    today_total = Payment.objects.filter(payment_date=today).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

    # 6-Month Revenue Trend
    revenue_trend_labels = []
    revenue_trend_values = []
    cursor = today.replace(day=1)
    months = []
    for _ in range(6):
        months.append(cursor)
        cursor = (cursor - datetime.timedelta(days=1)).replace(day=1)
    months.reverse()
    for month_start in months:
        next_month = (month_start.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
        tot = Payment.objects.filter(
            payment_date__gte=month_start, payment_date__lt=next_month
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        revenue_trend_labels.append(month_start.strftime("%b %Y"))
        revenue_trend_values.append(float(tot))

    recent_payments = Payment.objects.select_related("student", "fee_cycle").order_by("-payment_date", "-created_at")[:8]
    recent_admissions = Student.objects.order_by("-created_at")[:5]

    paid_students_count = sum(1 for s in active_students if s.is_fully_paid())
    due_students_count = len(students_with_dues)

    # Seating stats
    total_seats = occupied_seats = available_seats = None
    try:
        from seating.models import Seat
        total_seats = Seat.objects.count()
        occupied_seats = Seat.objects.filter(assignment__isnull=False).count()
        available_seats = total_seats - occupied_seats
    except Exception:
        pass

    # Attendance stats
    present_today_count = absent_today_count = attendance_pct_today = None
    try:
        from attendance.models import AttendanceRecord
        present_today_count = AttendanceRecord.objects.filter(date=today, status=AttendanceRecord.PRESENT).count()
        absent_today_count = AttendanceRecord.objects.filter(date=today, status=AttendanceRecord.ABSENT).count()
        if total_students:
            attendance_pct_today = round((present_today_count / total_students) * 100, 1)
    except Exception:
        pass

    # Backup & Health Status
    from backup_restore.views import _get_system_health
    health_info = _get_system_health()

    context = {
        "total_students": total_students,
        "paid_students_count": paid_students_count,
        "due_students_count": due_students_count,
        "overdue_students_count": overdue_students_count,
        "upcoming_renewals_count": upcoming_renewals_count,
        "total_current_due": total_current_due,
        "total_previous_due": total_previous_due,
        "total_outstanding": total_outstanding,
        "today_total": today_total,
        "this_month_total": this_month_total,
        "total_seats": total_seats,
        "occupied_seats": occupied_seats,
        "available_seats": available_seats,
        "present_today_count": present_today_count,
        "absent_today_count": absent_today_count,
        "attendance_pct_today": attendance_pct_today,
        "health_info": health_info,
        "recent_payments": recent_payments,
        "recent_admissions": recent_admissions,
        "revenue_trend_labels": revenue_trend_labels,
        "revenue_trend_values": revenue_trend_values,
        "students_with_dues": students_with_dues[:8],
    }
    return render(request, "core/dashboard.html", context)


# ---------------------------------------------------------------------------
# 2. Students CRUD & Profile
# ---------------------------------------------------------------------------

STUDENT_DB_SORT_FIELDS = {
    "name": "name", "student_id": "student_id",
    "phone": "phone_number", "father_phone": "father_phone_number",
    "father_name": "father_name", "joined_date": "joined_date",
    "seat": "seat_assignment__seat__seat_number",
}


@staff_member_required(login_url="login")
def student_list(request):
    form = StudentSearchForm(request.GET or None)
    students = Student.objects.all().select_related("seat_assignment__seat").prefetch_related("fee_cycles", "payments")

    q = form.data.get("q", "").strip() if form.is_bound else ""
    status = form.data.get("status", "").strip() if form.is_bound else ""
    fee_status = form.data.get("fee_status", "").strip() if form.is_bound else ""
    sort = request.GET.get("sort", "")
    sort_field = sort.lstrip("-")
    sort_desc = sort.startswith("-")

    if q:
        query = (
            Q(name__icontains=q) | Q(student_id__icontains=q)
            | Q(phone_number__icontains=q) | Q(father_phone_number__icontains=q)
        )
        if q.isdigit():
            query |= Q(seat_assignment__seat__seat_number=int(q))
        students = students.filter(query)

    if status == "active":
        students = students.filter(is_active=True)
    elif status == "inactive":
        students = students.filter(is_active=False)

    if sort_field in STUDENT_DB_SORT_FIELDS:
        field = STUDENT_DB_SORT_FIELDS[sort_field]
        students = students.order_by(
            F(field).desc(nulls_last=True) if sort_desc else F(field).asc(nulls_last=True)
        )

    # Filter by fee status in Python (derived property)
    student_items = list(students)
    if fee_status == "paid":
        student_items = [s for s in student_items if s.is_fully_paid()]
    elif fee_status == "due":
        student_items = [s for s in student_items if s.total_outstanding_due() > 0 and s.payment_status == Student.DUE]
    elif fee_status == "overdue":
        student_items = [s for s in student_items if s.payment_status == Student.OVERDUE]

    # Computed field sorting
    if sort_field == "paid_amount":
        student_items.sort(key=lambda s: s.total_paid(), reverse=sort_desc)
    elif sort_field in ("due_amount", "due"):
        student_items.sort(key=lambda s: s.total_outstanding_due(), reverse=sort_desc)
    elif sort_field == "payment_status":
        student_items.sort(key=lambda s: s.payment_status, reverse=sort_desc)

    current_query_string = request.GET.urlencode()
    return render(request, "core/student_list.html", {
        "students": student_items,
        "form": form,
        "sort": sort,
        "fee_status": fee_status,
        "total_count": len(student_items),
        "current_query_string": current_query_string,
    })


@staff_member_required(login_url="login")
def student_detail(request, student_id):
    student = get_object_or_404(
        Student.objects.select_related("seat_assignment__seat"),
        student_id=student_id,
    )
    fee_cycles = student.fee_cycles.filter(is_deleted=False).order_by("-cycle_start")
    payments = student.payments.select_related("fee_cycle").order_by("-payment_date", "-created_at")
    due_adjustments = student.due_adjustments.select_related("fee_cycle", "adjusted_by").order_by("-adjusted_at")
    raw_from_query = request.GET.get("from_query", "")
    # Allow only known student-list filter keys while preserving incoming order.
    allowed_keys = {"q", "status", "fee_status", "sort"}
    safe_qd = QueryDict(mutable=True)
    if raw_from_query:
        parsed = QueryDict(raw_from_query)
        for key in parsed:
            if key in allowed_keys:
                safe_qd[key] = parsed[key]
    from_query = safe_qd.urlencode()

    context = {
        "student": student,
        "fee_cycles": fee_cycles,
        "payments": payments,
        "due_adjustments": due_adjustments,
        "total_paid": student.total_paid(),
        "total_due": student.total_outstanding_due(),
        "current_due": student.current_cycle_due(),
        "previous_due": student.previous_outstanding_due(),
        "from_query": from_query,
    }
    return render(request, "core/student_detail.html", context)


@staff_member_required(login_url="login")
def student_create(request):
    if request.method == "POST":
        form = StudentForm(request.POST, request.FILES)
        if form.is_valid():
            with transaction.atomic():
                student = form.save()
                # 1. Generate all fee cycles up to today (R02, R20)
                student.generate_cycles_up_to_today()

                # 2. Handle seat assignment if selected (R05, R13)
                assigned_seat = form.cleaned_data.get("assigned_seat")
                course = form.cleaned_data.get("course", "")
                batch = form.cleaned_data.get("batch", "")
                if assigned_seat:
                    from seating.models import SeatAssignment
                    SeatAssignment.objects.filter(student=student).delete()
                    SeatAssignment.objects.filter(seat=assigned_seat).delete()
                    SeatAssignment.objects.create(
                        student=student,
                        seat=assigned_seat,
                        course=course,
                        batch=batch,
                    )

            messages.success(request, f"Student {student.name} ({student.student_id}) enrolled successfully.")
            return redirect("student_detail", student_id=student.student_id)
    else:
        form = StudentForm()
    return render(request, "core/student_form.html", {"form": form, "is_new": True})


@staff_member_required(login_url="login")
def student_edit(request, student_id):
    student = get_object_or_404(Student, student_id=student_id)
    if request.method == "POST":
        form = StudentForm(request.POST, request.FILES, instance=student)
        if form.is_valid():
            with transaction.atomic():
                student = form.save()
                # Handle seat assignment updates
                assigned_seat = form.cleaned_data.get("assigned_seat")
                course = form.cleaned_data.get("course", "")
                batch = form.cleaned_data.get("batch", "")
                from seating.models import SeatAssignment
                if assigned_seat:
                    SeatAssignment.objects.filter(student=student).exclude(seat=assigned_seat).delete()
                    SeatAssignment.objects.filter(seat=assigned_seat).exclude(student=student).delete()
                    SeatAssignment.objects.update_or_create(
                        student=student,
                        defaults={"seat": assigned_seat, "course": course, "batch": batch},
                    )
                else:
                    SeatAssignment.objects.filter(student=student).delete()

                # Ensure cycles are updated up to today
                student.generate_cycles_up_to_today()

            messages.success(request, f"Updated profile for {student.name}.")
            return redirect("student_detail", student_id=student.student_id)
    else:
        form = StudentForm(instance=student)
    return render(request, "core/student_form.html", {"form": form, "is_new": False, "student": student})


@staff_member_required(login_url="login")
@permission_required("core.delete_student", raise_exception=True)
def student_delete(request, student_id):
    student = get_object_or_404(Student, student_id=student_id)
    if request.method == "POST":
        name = student.name
        student.delete()
        messages.success(request, f"Student {name} and associated records permanently deleted.")
        return redirect("student_list")
    return render(request, "core/confirm_delete.html", {
        "object": student,
        "title": f"Delete {student.name}?",
        "warning": "This will permanently remove the student profile, fee cycles, and payment history.",
        "cancel_url": "student_detail",
        "cancel_url_arg": student.student_id,
    })


@staff_member_required(login_url="login")
def student_payment_page(request, student_id):
    """
    Dedicated fee collection page for a specific student.
    """
    student = get_object_or_404(Student, student_id=student_id)

    if request.method == "POST":
        form = PaymentForm(request.POST, student=student)
        if form.is_valid():
            _record_and_allocate_payment(form, student, request.user)
            messages.success(request, f"Payment of ₹{form.cleaned_data['amount']} recorded for {student.name}.")
            return redirect("student_payment_page", student_id=student.student_id)
    else:
        initial_amount = student.total_outstanding_due()
        form = PaymentForm(student=student, initial={"amount": initial_amount if initial_amount > 0 else ""})

    payments = student.payments.select_related("fee_cycle").order_by("-payment_date", "-created_at")
    fee_cycles = student.fee_cycles.filter(is_deleted=False).order_by("-cycle_start")

    return render(request, "core/student_payment_page.html", {
        "student": student,
        "form": form,
        "payments": payments,
        "fee_cycles": fee_cycles,
    })


@staff_member_required(login_url="login")
def export_students(request):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="jasbee_students.csv"'
    response["X-Content-Type-Options"] = "nosniff"
    writer = csv.writer(response)
    writer.writerow([
        "Student ID", "Name", "Phone", "Father Name", "Father Phone",
        "Date of Birth", "Email", "Address", "Monthly Fee", "Total Paid",
        "Total Outstanding", "Fee Status", "Active", "Admission Date",
    ])
    for s in Student.objects.all():
        writer.writerow([
            sanitize_spreadsheet_cell(s.student_id),
            sanitize_spreadsheet_cell(s.name),
            sanitize_spreadsheet_cell(s.phone_number),
            sanitize_spreadsheet_cell(s.father_name),
            sanitize_spreadsheet_cell(s.father_phone_number),
            s.date_of_birth,
            sanitize_spreadsheet_cell(s.email or ""),
            sanitize_spreadsheet_cell(s.address),
            s.default_monthly_fee,
            s.total_paid(),
            s.total_outstanding_due(),
            sanitize_spreadsheet_cell(s.get_payment_status_display()),
            "Yes" if s.is_active else "No",
            s.joined_date,
        ])
    return response


# ---------------------------------------------------------------------------
# 3. Fees & Payments
# ---------------------------------------------------------------------------

@staff_member_required(login_url="login")
def current_fees(request):
    """
    Overview of current active fee cycles for all active students.
    """
    students = Student.objects.filter(is_active=True).prefetch_related("fee_cycles", "payments")
    items = []
    for s in students:
        cycle = s.current_fee_cycle()
        items.append({
            "student": s,
            "cycle": cycle,
            "fee_amount": cycle.fee_amount if cycle else s.default_monthly_fee,
            "paid_amount": cycle.paid_amount() if cycle else 0,
            "due_amount": cycle.due_amount() if cycle else 0,
            "status": cycle.get_financial_status_display() if cycle else "N/A",
            "cycle_dates": f"{cycle.cycle_start:%d %b} - {cycle.cycle_end:%d %b %Y}" if cycle else "—",
        })

    # Search filter
    q = request.GET.get("q", "").strip()
    if q:
        items = [i for i in items if q.lower() in i["student"].name.lower() or q.lower() in i["student"].student_id.lower()]

    current_query_string = request.GET.urlencode()
    return render(request, "core/current_fees.html", {
        "items": items,
        "q": q,
        "total_count": len(items),
        "current_query_string": current_query_string,
    })


@staff_member_required(login_url="login")
def due_payments(request):
    """
    List of students with outstanding dues, showing current vs previous dues breakdown.
    """
    active_students = Student.objects.filter(is_active=True).prefetch_related("fee_cycles", "payments")
    due_items = []

    for s in active_students:
        tot_due = s.total_outstanding_due()
        if tot_due > 0:
            due_items.append({
                "student": s,
                "current_due": s.current_cycle_due(),
                "previous_due": s.previous_outstanding_due(),
                "total_due": tot_due,
                "status": s.get_payment_status_display(),
                "due_cycles": s.due_fee_cycles(),
            })

    q = request.GET.get("q", "").strip()
    if q:
        due_items = [i for i in due_items if q.lower() in i["student"].name.lower() or q.lower() in i["student"].student_id.lower()]

    total_due_sum = sum((i["total_due"] for i in due_items), Decimal("0.00"))
    current_query_string = request.GET.urlencode()

    return render(request, "core/due_payments.html", {
        "due_items": due_items,
        "total_due_sum": total_due_sum,
        "total_count": len(due_items),
        "q": q,
        "current_query_string": current_query_string,
    })


@staff_member_required(login_url="login")
def fee_cycles(request):
    """
    Complete chronological list of active fee cycles.
    """
    cycles = FeeCycle.objects.filter(is_deleted=False).select_related("student").order_by("-cycle_start")

    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()

    if q:
        cycles = cycles.filter(Q(student__name__icontains=q) | Q(student__student_id__icontains=q))

    cycle_list = list(cycles)
    if status == "paid":
        cycle_list = [c for c in cycle_list if c.is_paid]
    elif status == "due":
        cycle_list = [c for c in cycle_list if not c.is_paid and not c.is_overdue]
    elif status == "overdue":
        cycle_list = [c for c in cycle_list if c.is_overdue]

    current_query_string = request.GET.urlencode()
    return render(request, "core/fee_cycles.html", {
        "cycles": cycle_list,
        "q": q,
        "status": status,
        "total_count": len(cycle_list),
        "current_query_string": current_query_string,
    })


@staff_member_required(login_url="login")
def removed_cycles(request):
    """
    List of soft-deleted fee cycles with options to Restore or Permanently Delete.
    """
    cycles = FeeCycle.objects.filter(is_deleted=True).select_related("student").order_by("-deleted_at")
    return render(request, "core/removed_cycles.html", {"cycles": cycles, "total_count": cycles.count()})


@staff_member_required(login_url="login")
def fee_cycle_create(request, student_id):
    student = get_object_or_404(Student, student_id=student_id)
    if request.method == "POST":
        form = FeeCycleForm(request.POST)
        if form.is_valid():
            cycle = form.save(commit=False)
            cycle.student = student
            cycle.save()
            messages.success(request, f"Added fee cycle for {student.name} ({cycle.cycle_start:%d %b %Y} - {cycle.cycle_end:%d %b %Y}).")
            return redirect("student_detail", student_id=student.student_id)
    else:
        next_start = student.next_cycle_start()
        _, next_end = compute_cycle_dates(next_start, student.custom_cycle_days)
        fee_amt = student.current_monthly_fee() or student.default_monthly_fee
        form = FeeCycleForm(initial={"cycle_start": next_start, "cycle_end": next_end, "fee_amount": fee_amt})

    return render(request, "core/fee_record_form.html", {
        "form": form, "student": student, "is_new": True,
    })


@staff_member_required(login_url="login")
def fee_cycle_edit(request, cycle_id):
    cycle = get_object_or_404(FeeCycle, pk=cycle_id)
    if request.method == "POST":
        form = FeeCycleForm(request.POST, instance=cycle)
        if form.is_valid():
            form.save()
            messages.success(request, f"Updated fee cycle for {cycle.student.name}.")
            return redirect("student_detail", student_id=cycle.student.student_id)
    else:
        form = FeeCycleForm(instance=cycle)
    return render(request, "core/fee_record_form.html", {
        "form": form, "student": cycle.student, "is_new": False, "record": cycle,
    })


@staff_member_required(login_url="login")
@require_POST
def fee_cycle_toggle_reminder(request, cycle_id):
    cycle = get_object_or_404(FeeCycle, pk=cycle_id)
    cycle.reminder_enabled = not cycle.reminder_enabled
    cycle.save(update_fields=["reminder_enabled", "updated_at"])
    status = "enabled" if cycle.reminder_enabled else "cancelled"
    messages.success(request, f"Reminder {status} for cycle {cycle.cycle_start:%b %Y}.")
    return redirect("student_detail", student_id=cycle.student.student_id)


@staff_member_required(login_url="login")
@require_POST
def fee_cycle_delete(request, cycle_id):
    """Soft deletes a fee cycle (POST-only with CSRF)."""
    cycle = get_object_or_404(FeeCycle, pk=cycle_id)
    student_id = cycle.student.student_id
    cycle.is_deleted = True
    cycle.deleted_at = timezone.now()
    cycle.save(update_fields=["is_deleted", "deleted_at", "updated_at"])
    messages.success(request, f"Fee cycle moved to Removed Cycles. You can restore it anytime.")
    return redirect("student_detail", student_id=student_id)


@staff_member_required(login_url="login")
@require_POST
def fee_cycle_restore(request, cycle_id):
    """Restores a soft-deleted fee cycle."""
    cycle = get_object_or_404(FeeCycle, pk=cycle_id, is_deleted=True)
    cycle.is_deleted = False
    cycle.deleted_at = None
    cycle.save(update_fields=["is_deleted", "deleted_at", "updated_at"])
    messages.success(request, f"Fee cycle restored for {cycle.student.name}.")
    return redirect("removed_cycles")


@superuser_required
def fee_cycle_purge(request, cycle_id):
    """Permanently purges a soft-deleted cycle with verification."""
    cycle = get_object_or_404(FeeCycle, pk=cycle_id, is_deleted=True)
    has_payments = cycle.payments.exists()

    if request.method == "POST":
        confirm_text = request.POST.get("confirm_text", "").strip()
        if confirm_text != "DELETE":
            messages.error(request, "You must type DELETE in all caps to permanently remove this record.")
            return redirect("removed_cycles")
        cycle.delete()
        messages.success(request, "Fee cycle permanently deleted.")
        return redirect("removed_cycles")

    return render(request, "core/cycle_purge_confirm.html", {
        "cycle": cycle,
        "has_payments": has_payments,
    })


def _record_and_allocate_payment(form, student, user):
    """
    Helper function to record payment and allocate it cleanly:
    - If a specific fee cycle is selected, links directly.
    - If no specific cycle is selected, auto-allocates to student's oldest outstanding cycles first!
    """
    total_amount = form.cleaned_data["amount"]
    specified_cycle = form.cleaned_data.get("fee_cycle")
    method = form.cleaned_data["method"]
    payment_date = form.cleaned_data["payment_date"]
    ref_note = form.cleaned_data["reference_note"]

    with transaction.atomic():
        if specified_cycle:
            Payment.objects.create(
                student=student,
                fee_cycle=specified_cycle,
                amount=total_amount,
                method=method,
                payment_date=payment_date,
                reference_note=ref_note,
                recorded_by=user,
            )
        else:
            # Auto-allocate oldest cycle first
            due_cycles = student.due_fee_cycles()
            remaining_to_allocate = total_amount

            if due_cycles:
                for c in due_cycles:
                    if remaining_to_allocate <= 0:
                        break
                    cycle_due = c.due_amount()
                    alloc_amt = min(remaining_to_allocate, cycle_due)
                    Payment.objects.create(
                        student=student,
                        fee_cycle=c,
                        amount=alloc_amt,
                        method=method,
                        payment_date=payment_date,
                        reference_note=ref_note,
                        recorded_by=user,
                    )
                    remaining_to_allocate -= alloc_amt

            # If there's still leftover amount or no due cycles, link to latest active cycle
            if remaining_to_allocate > 0:
                latest_cycle = student.current_fee_cycle()
                Payment.objects.create(
                    student=student,
                    fee_cycle=latest_cycle,
                    amount=remaining_to_allocate,
                    method=method,
                    payment_date=payment_date,
                    reference_note=ref_note,
                    recorded_by=user,
                )


@staff_member_required(login_url="login")
def payment_list(request):
    form = PaymentSearchForm(request.GET or None)
    payments = Payment.objects.select_related("student", "fee_cycle", "recorded_by").order_by("-payment_date", "-created_at")

    q = form.data.get("q", "").strip() if form.is_bound else ""
    method = form.data.get("method", "").strip() if form.is_bound else ""
    date_from = form.data.get("date_from", "").strip() if form.is_bound else ""
    date_to = form.data.get("date_to", "").strip() if form.is_bound else ""

    if q:
        payments = payments.filter(
            Q(student__name__icontains=q) | Q(student__student_id__icontains=q)
            | Q(receipt_number__icontains=q) | Q(reference_note__icontains=q)
        )
    if method in (Payment.CASH, Payment.ONLINE):
        payments = payments.filter(method=method)
    if date_from:
        payments = payments.filter(payment_date__gte=date_from)
    if date_to:
        payments = payments.filter(payment_date__lte=date_to)

    total_amount = payments.aggregate(tot=Sum("amount"))["tot"] or Decimal("0.00")
    current_query_string = request.GET.urlencode()

    return render(request, "core/payment_list.html", {
        "payments": payments,
        "form": form,
        "total_amount": total_amount,
        "total_count": payments.count(),
        "current_query_string": current_query_string,
    })


@staff_member_required(login_url="login")
def record_payment(request):
    if request.method == "POST":
        form = PaymentForm(request.POST)
        if form.is_valid():
            student = form.cleaned_data["student"]
            _record_and_allocate_payment(form, student, request.user)
            messages.success(request, f"Payment of ₹{form.cleaned_data['amount']} recorded for {student.name}.")
            return redirect("payment_list")
    else:
        form = PaymentForm()

    recent = Payment.objects.select_related("student", "fee_cycle").order_by("-created_at")[:10]
    return render(request, "core/payment_form.html", {"form": form, "recent": recent, "is_new": True})


@staff_member_required(login_url="login")
def payment_edit(request, payment_id):
    payment = get_object_or_404(Payment, pk=payment_id)
    if request.method == "POST":
        form = PaymentForm(request.POST, instance=payment)
        if form.is_valid():
            form.save()
            messages.success(request, f"Payment #{payment.receipt_number} updated.")
            return redirect("payment_list")
    else:
        form = PaymentForm(instance=payment)
    return render(request, "core/payment_form.html", {"form": form, "is_new": False, "payment": payment})


@staff_member_required(login_url="login")
@permission_required("core.delete_payment", raise_exception=True)
def payment_delete(request, payment_id):
    payment = get_object_or_404(Payment, pk=payment_id)
    if request.method == "POST":
        receipt_no = payment.receipt_number
        name = payment.student.name
        payment.delete()
        messages.success(request, f"Deleted payment {receipt_no} for {name}.")
        return redirect("payment_list")
    return render(request, "core/confirm_delete.html", {
        "object": payment,
        "title": f"Delete Payment {payment.receipt_number} (₹{payment.amount})?",
        "warning": "This will remove the payment from student ledger and increase their outstanding balance.",
        "cancel_url": "payment_list",
    })


@staff_member_required(login_url="login")
def payment_receipt(request, payment_id):
    payment = get_object_or_404(Payment.objects.select_related("student", "fee_cycle"), pk=payment_id)
    setting = SystemSetting.get_solo()
    return render(request, "core/payment_receipt.html", {
        "payment": payment, "student": payment.student, "setting": setting,
    })


@staff_member_required(login_url="login")
def payment_receipt_pdf_view(request, payment_id):
    payment = get_object_or_404(Payment.objects.select_related("student", "fee_cycle"), pk=payment_id)
    pdf_bytes = render_receipt_pdf(payment)
    filename = safe_attachment_filename(
        f"receipt_{payment.student.student_id}_{payment.receipt_number}.pdf",
        default="receipt.pdf",
    )
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@staff_member_required(login_url="login")
@permission_required("core.cancel_due", raise_exception=True)
def cancel_due(request, student_id):
    """Waive or adjust a student's due balance safely with non-destructive DueAdjustment."""
    student = get_object_or_404(Student, student_id=student_id)
    total_due = student.total_outstanding_due()

    if total_due <= 0:
        messages.warning(request, f"{student.name} has no outstanding due to cancel.")
        return redirect("student_detail", student_id=student.student_id)

    if request.method == "POST":
        form = DueAdjustmentForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                due_cycles = student.due_fee_cycles()
                for c in due_cycles:
                    cycle_due = c.due_amount()
                    if cycle_due > 0:
                        DueAdjustment.objects.create(
                            student=student,
                            fee_cycle=c,
                            amount=cycle_due,
                            reason=form.cleaned_data["reason"],
                            remarks=form.cleaned_data["remarks"],
                            adjusted_by=request.user,
                        )
            messages.success(request, f"Due of ₹{total_due} waived for {student.name}. Payment records remain untouched.")
            return redirect("student_detail", student_id=student.student_id)
    else:
        form = DueAdjustmentForm(initial={"amount": total_due})

    return render(request, "core/cancel_due_confirm.html", {
        "form": form, "student": student, "total_due": total_due,
    })


@staff_member_required(login_url="login")
def due_cancellation_log(request):
    logs = DueAdjustment.objects.select_related("student", "fee_cycle", "adjusted_by").order_by("-adjusted_at")
    total_waived = DueAdjustment.objects.aggregate(t=Sum("amount"))["t"] or Decimal("0.00")
    return render(request, "core/due_cancellation_log.html", {
        "logs": logs, "total_waived": total_waived,
    })


# ---------------------------------------------------------------------------
# 4. Reports Center
# ---------------------------------------------------------------------------

@staff_member_required(login_url="login")
def reports_hub(request):
    return render(request, "core/reports_hub.html")


@staff_member_required(login_url="login")
def report_students(request):
    status = request.GET.get("status", "all")
    students = Student.objects.all().select_related("seat_assignment__seat")
    if status == "active":
        students = students.filter(is_active=True)
    elif status == "inactive":
        students = students.filter(is_active=False)

    fmt = request.GET.get("export")
    if fmt == "csv":
        safe_status = status if status in ("all", "active", "inactive") else "all"
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="{safe_attachment_filename(f"students_report_{safe_status}.csv")}"'
        response["X-Content-Type-Options"] = "nosniff"
        writer = csv.writer(response)
        writer.writerow(["Student ID", "Name", "Phone", "Father Name", "Seat", "Status", "Total Paid", "Total Due"])
        for s in students:
            seat_num = s.seat_assignment.seat.seat_number if hasattr(s, "seat_assignment") else "—"
            writer.writerow([
                sanitize_spreadsheet_cell(s.student_id),
                sanitize_spreadsheet_cell(s.name),
                sanitize_spreadsheet_cell(s.phone_number),
                sanitize_spreadsheet_cell(s.father_name),
                sanitize_spreadsheet_cell(seat_num),
                "Active" if s.is_active else "Inactive",
                s.total_paid(),
                s.total_outstanding_due(),
            ])
        return response

    return render(request, "core/report_students.html", {"students": students, "status": status})


@staff_member_required(login_url="login")
def report_fees(request):
    cycles = FeeCycle.objects.filter(is_deleted=False).select_related("student").order_by("-cycle_start")
    total_billed = cycles.aggregate(t=Sum("fee_amount"))["t"] or Decimal("0.00")
    total_paid = sum((c.paid_amount() for c in cycles), Decimal("0.00"))
    total_due = sum((c.due_amount() for c in cycles), Decimal("0.00"))

    fmt = request.GET.get("export")
    if fmt == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="fee_cycles_report.csv"'
        response["X-Content-Type-Options"] = "nosniff"
        writer = csv.writer(response)
        writer.writerow(["Student ID", "Student Name", "Cycle Start", "Cycle End", "Fee (Rs)", "Paid (Rs)", "Due (Rs)", "Status"])
        for c in cycles:
            writer.writerow([
                sanitize_spreadsheet_cell(c.student.student_id),
                sanitize_spreadsheet_cell(c.student.name),
                c.cycle_start,
                c.cycle_end,
                c.fee_amount,
                c.paid_amount(),
                c.due_amount(),
                sanitize_spreadsheet_cell(c.get_financial_status_display()),
            ])
        return response

    return render(request, "core/report_fees.html", {
        "cycles": cycles[:100], "total_billed": total_billed, "total_paid": total_paid, "total_due": total_due,
    })


@staff_member_required(login_url="login")
def balance_sheet(request):
    form = BalanceSheetFilterForm(request.GET or None)
    if form.is_valid():
        range_key = form.cleaned_data.get("range") or "this_month"
        custom_from = form.cleaned_data.get("date_from")
        custom_to = form.cleaned_data.get("date_to")
    else:
        range_key = "this_month"
        custom_from = custom_to = None
    start, end = _date_range_for(range_key, custom_from, custom_to)

    payments = Payment.objects.all()
    if start and end:
        payments = payments.filter(payment_date__gte=start, payment_date__lte=end)

    by_method = payments.values("method").annotate(total=Sum("amount")).order_by("method")
    method_totals = {row["method"]: row["total"] for row in by_method}
    cash_total = method_totals.get(Payment.CASH, Decimal("0.00")) or Decimal("0.00")
    online_total = method_totals.get(Payment.ONLINE, Decimal("0.00")) or Decimal("0.00")
    grand_total = cash_total + online_total

    active_students = Student.objects.filter(is_active=True)
    total_outstanding = sum((s.total_outstanding_due() for s in active_students), Decimal("0.00"))

    waived_qs = DueAdjustment.objects.all()
    if start and end:
        waived_qs = waived_qs.filter(adjusted_at__date__gte=start, adjusted_at__date__lte=end)
    total_waived = waived_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

    context = {
        "form": form,
        "range_key": range_key,
        "start": start,
        "end": end,
        "cash_total": cash_total,
        "online_total": online_total,
        "grand_total": grand_total,
        "total_outstanding": total_outstanding,
        "total_waived": total_waived,
        "payments": payments.select_related("student", "fee_cycle").order_by("-payment_date", "-created_at")[:100],
        "payment_count": payments.count(),
    }
    return render(request, "core/balance_sheet.html", context)


@staff_member_required(login_url="login")
def balance_sheet_export(request, fmt):
    range_key = request.GET.get("range", "this_month")
    start, end = _date_range_for(range_key)
    payments = Payment.objects.select_related("student", "fee_cycle").order_by("-payment_date", "-created_at")
    if start and end:
        payments = payments.filter(payment_date__gte=start, payment_date__lte=end)

    safe_range = range_key if range_key in {"this_month", "last_month", "this_year", "all_time", "custom"} else "this_month"
    if fmt == "xlsx":
        content = payments_to_excel(payments, safe_range)
        response = HttpResponse(
            content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        response["Content-Disposition"] = f'attachment; filename="{safe_attachment_filename(f"jasbee_payment_report_{safe_range}.xlsx")}"'
    else:
        content = payments_to_pdf(payments, safe_range)
        response = HttpResponse(content, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{safe_attachment_filename(f"jasbee_payment_report_{safe_range}.pdf")}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@staff_member_required(login_url="login")
def reminder_log_list(request):
    logs = ReminderHistory.objects.select_related("student", "fee_cycle", "rule").order_by("-created_at")
    return render(request, "core/reminder_log.html", {"logs": logs})


@staff_member_required(login_url="login")
@require_POST
def send_reminders_now(request):
    cache_key = "send_reminders_now_throttle"
    if cache.get(cache_key):
        messages.warning(request, "A reminder check was just performed. Please wait a minute before running again.")
    else:
        cache.set(cache_key, True, timeout=30)
        stats = process_all_reminders(dry_run=False, force=True)
        messages.success(
            request,
            f"Reminder process complete: {stats['sent']} email(s) sent, {stats['skipped']} skipped ({stats['no_email']} without email)."
        )
    return redirect("reminder_log")


@staff_member_required(login_url="login")
def report_log_list(request):
    logs = ReportLog.objects.all().order_by("-sent_at")
    return render(request, "core/report_log.html", {"logs": logs})


@superuser_required
@require_POST
def send_report_now(request):
    from django.conf import settings as django_settings
    if not getattr(django_settings, "REPORT_RECIPIENTS", []):
        messages.warning(request, "No REPORT_RECIPIENTS configured. Set REPORT_RECIPIENTS in .env before sending reports.")
        return redirect("report_log")
    try:
        call_command("send_payment_reports", "--period", "MANUAL")
        messages.success(request, "Report email dispatched to configured recipients.")
    except Exception:
        messages.error(request, "Failed to dispatch report email. Check email configuration and logs.")
    return redirect("report_log")


# ---------------------------------------------------------------------------
# 5. Settings: Reminder Settings, System Settings (superuser-only)
# ---------------------------------------------------------------------------

@superuser_required
def reminder_settings(request):
    config = ReminderConfiguration.get_solo()
    rules = ReminderRule.objects.all().order_by("order", "days_offset")

    if request.method == "POST":
        form = ReminderConfigForm(request.POST, instance=config)
        if form.is_valid():
            form.save()
            messages.success(request, "Reminder configuration saved.")
            return redirect("reminder_settings")
    else:
        form = ReminderConfigForm(instance=config)

    return render(request, "core/reminder_settings.html", {
        "config": config,
        "rules": rules,
        "form": form,
    })


@superuser_required
def reminder_rule_create(request):
    if request.method == "POST":
        form = ReminderRuleForm(request.POST)
        if form.is_valid():
            rule = form.save()
            messages.success(request, f"Reminder rule '{rule.name}' created.")
            return redirect("reminder_settings")
    else:
        form = ReminderRuleForm(initial={
            "is_enabled": True,
            "message_template": (
                "Hello {{student_name}},\n\n"
                "Your fee of ₹{{due_amount}} for the cycle {{cycle_start}} to {{cycle_end}} "
                "is due on {{due_date}}.\n\n"
                "Thank you,\n{{institute_name}}"
            ),
        })
    return render(request, "core/reminder_rule_form.html", {"form": form, "is_new": True})


@superuser_required
def reminder_rule_edit(request, rule_id):
    rule = get_object_or_404(ReminderRule, pk=rule_id)
    if request.method == "POST":
        form = ReminderRuleForm(request.POST, instance=rule)
        if form.is_valid():
            form.save()
            messages.success(request, f"Reminder rule '{rule.name}' updated.")
            return redirect("reminder_settings")
    else:
        form = ReminderRuleForm(instance=rule)
    return render(request, "core/reminder_rule_form.html", {"form": form, "is_new": False, "rule": rule})


@superuser_required
def reminder_rule_delete(request, rule_id):
    rule = get_object_or_404(ReminderRule, pk=rule_id)
    if request.method == "POST":
        name = rule.name
        rule.delete()
        messages.success(request, f"Reminder rule '{name}' deleted.")
        return redirect("reminder_settings")
    return render(request, "core/confirm_delete.html", {
        "object": rule,
        "title": f"Delete Rule '{rule.name}'?",
        "warning": "This rule will no longer trigger fee reminders.",
        "cancel_url": "reminder_settings",
    })


@superuser_required
@require_POST
def reminder_rule_toggle(request, rule_id):
    rule = get_object_or_404(ReminderRule, pk=rule_id)
    rule.is_enabled = not rule.is_enabled
    rule.save(update_fields=["is_enabled"])
    state = "enabled" if rule.is_enabled else "disabled"
    messages.success(request, f"Rule '{rule.name}' is now {state}.")
    return redirect("reminder_settings")


@superuser_required
def system_settings_view(request):
    setting = SystemSetting.get_solo()
    if request.method == "POST":
        form = SystemSettingForm(request.POST, request.FILES, instance=setting)
        if form.is_valid():
            form.save()
            messages.success(request, "System settings and branding updated.")
            return redirect("system_settings")
    else:
        form = SystemSettingForm(instance=setting)
    return render(request, "core/system_settings.html", {"form": form, "setting": setting})
