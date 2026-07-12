import calendar
import csv
import datetime

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.cache import cache
from django.core.management import call_command
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import (
    BalanceSheetFilterForm, PaymentForm, PaymentSearchForm, StudentForm, StudentSearchForm,
)
from .models import Payment, ReminderLog, Student

PAGE_SIZE = 25


def _date_range_for(range_key):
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
    else:  # this_month (default)
        start = today.replace(day=1)
        last_day = calendar.monthrange(today.year, today.month)[1]
        end = today.replace(day=last_day)
    return start, end


def _paginate(request, queryset, page_size=PAGE_SIZE):
    paginator = Paginator(queryset, page_size)
    page_number = request.GET.get("page", 1)
    return paginator.get_page(page_number)


# ---------------------------------------------------------------------------
# Dashboard / portal home
# ---------------------------------------------------------------------------

@staff_member_required(login_url="login")
def dashboard(request):
    active_students = Student.objects.filter(is_active=True)
    total_students = active_students.count()

    students_with_dues = [s for s in active_students if s.amount_due() > 0]
    total_to_recover = sum((s.amount_due() for s in students_with_dues), start=0)

    this_month_start = timezone.now().date().replace(day=1)
    this_month_total = Payment.objects.filter(
        payment_date__gte=this_month_start
    ).aggregate(total=Sum("amount"))["total"] or 0

    recent_payments = Payment.objects.select_related("student").order_by("-payment_date")[:8]
    recent_admissions = Student.objects.order_by("-created_at")[:5]

    # Seat stats, read-only cross-app query — seating app owns these models.
    try:
        from seating.models import Seat
        total_seats = Seat.objects.count()
        occupied_seats = Seat.objects.filter(assignment__isnull=False).count()
        available_seats = total_seats - occupied_seats
    except Exception:
        total_seats = occupied_seats = available_seats = None

    context = {
        "total_students": total_students,
        "students_with_dues": students_with_dues,
        "total_to_recover": total_to_recover,
        "this_month_total": this_month_total,
        "recent_payments": recent_payments,
        "recent_admissions": recent_admissions,
        "pending_payments_count": len(students_with_dues),
        "total_seats": total_seats,
        "occupied_seats": occupied_seats,
        "available_seats": available_seats,
    }
    return render(request, "core/dashboard.html", context)


# ---------------------------------------------------------------------------
# Students — full CRUD
# ---------------------------------------------------------------------------

@staff_member_required(login_url="login")
def student_list(request):
    form = StudentSearchForm(request.GET or None)
    students = Student.objects.all()
    q = form.data.get("q") if form.is_bound else ""
    status = form.data.get("status") if form.is_bound else ""
    if q:
        students = students.filter(
            Q(name__icontains=q) | Q(student_id__icontains=q)
            | Q(phone_number__icontains=q) | Q(father_phone_number__icontains=q)
        )
    if status == "active":
        students = students.filter(is_active=True)
    elif status == "inactive":
        students = students.filter(is_active=False)

    page_obj = _paginate(request, students)
    return render(request, "core/student_list.html", {
        "students": page_obj, "page_obj": page_obj, "form": form,
    })


@staff_member_required(login_url="login")
def student_detail(request, student_id):
    student = get_object_or_404(Student, student_id=student_id)
    payments = student.payments.all()[:30]
    return render(request, "core/student_detail.html", {"student": student, "payments": payments})


@staff_member_required(login_url="login")
def student_create(request):
    if request.method == "POST":
        form = StudentForm(request.POST, request.FILES)
        if form.is_valid():
            student = form.save()
            messages.success(request, f"Added student {student.name} ({student.student_id}).")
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
            form.save()
            messages.success(request, f"Updated {student.name}.")
            return redirect("student_detail", student_id=student.student_id)
    else:
        form = StudentForm(instance=student)
    return render(request, "core/student_form.html", {"form": form, "is_new": False, "student": student})


@staff_member_required(login_url="login")
def student_delete(request, student_id):
    student = get_object_or_404(Student, student_id=student_id)
    if request.method == "POST":
        name = student.name
        student.delete()
        messages.success(request, f"Deleted {name} and all their payment records.")
        return redirect("student_list")
    return render(request, "core/confirm_delete.html", {
        "object": student,
        "title": f"Delete {student.name}?",
        "warning": "This permanently deletes the student and every payment record linked to them. This cannot be undone.",
        "cancel_url": "student_detail", "cancel_url_arg": student.student_id,
    })


@staff_member_required(login_url="login")
def export_students(request):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="jasbee_students.csv"'
    writer = csv.writer(response)
    writer.writerow([
        "Student ID", "Name", "Phone", "Father's Name", "Father's Phone",
        "Date of Birth", "Email", "Address", "Total Fee", "Total Paid",
        "Amount Due", "Active", "Joined Date",
    ])
    for s in Student.objects.all():
        writer.writerow([
            s.student_id, s.name, s.phone_number, s.father_name, s.father_phone_number,
            s.date_of_birth, s.email, s.address, s.total_fee, s.total_paid(),
            s.amount_due(), "Yes" if s.is_active else "No", s.joined_date,
        ])
    return response


# ---------------------------------------------------------------------------
# Payments — full CRUD + list with search/filter/pagination
# ---------------------------------------------------------------------------

@staff_member_required(login_url="login")
def payment_list(request):
    form = PaymentSearchForm(request.GET or None)
    payments = Payment.objects.select_related("student").order_by("-payment_date")
    q = form.data.get("q") if form.is_bound else ""
    method = form.data.get("method") if form.is_bound else ""
    if q:
        payments = payments.filter(
            Q(student__name__icontains=q) | Q(student__student_id__icontains=q)
            | Q(reference_note__icontains=q)
        )
    if method in (Payment.CASH, Payment.ONLINE):
        payments = payments.filter(method=method)

    page_obj = _paginate(request, payments)
    return render(request, "core/payment_list.html", {
        "payments": page_obj, "page_obj": page_obj, "form": form,
    })


@staff_member_required(login_url="login")
def record_payment(request):
    if request.method == "POST":
        form = PaymentForm(request.POST)
        if form.is_valid():
            payment = form.save(commit=False)
            payment.recorded_by = request.user
            payment.save()
            messages.success(
                request, f"Recorded ₹{payment.amount} ({payment.get_method_display()}) for {payment.student.name}."
            )
            return redirect("record_payment")
    else:
        form = PaymentForm()
    recent = Payment.objects.select_related("student").order_by("-created_at")[:10]
    return render(request, "core/payment_form.html", {"form": form, "recent": recent, "is_new": True})


@staff_member_required(login_url="login")
def payment_edit(request, payment_id):
    payment = get_object_or_404(Payment, pk=payment_id)
    if request.method == "POST":
        form = PaymentForm(request.POST, instance=payment)
        if form.is_valid():
            form.save()
            messages.success(request, "Payment updated.")
            return redirect("payment_list")
    else:
        form = PaymentForm(instance=payment)
    return render(request, "core/payment_form.html", {"form": form, "is_new": False, "payment": payment})


@staff_member_required(login_url="login")
def payment_delete(request, payment_id):
    payment = get_object_or_404(Payment, pk=payment_id)
    if request.method == "POST":
        student_name = payment.student.name
        amount = payment.amount
        payment.delete()
        messages.success(request, f"Deleted ₹{amount} payment for {student_name}.")
        return redirect("payment_list")
    return render(request, "core/confirm_delete.html", {
        "object": payment,
        "title": f"Delete this ₹{payment.amount} payment?",
        "warning": f"This removes the payment from {payment.student.name}'s record and reduces their total paid. This cannot be undone.",
        "cancel_url": "payment_list",
    })


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

@staff_member_required(login_url="login")
def balance_sheet(request):
    form = BalanceSheetFilterForm(request.GET or None)
    range_key = request.GET.get("range", "this_month")
    start, end = _date_range_for(range_key)

    payments = Payment.objects.all()
    if start and end:
        payments = payments.filter(payment_date__gte=start, payment_date__lte=end)

    by_method = payments.values("method").annotate(total=Sum("amount")).order_by("method")
    method_totals = {row["method"]: row["total"] for row in by_method}
    cash_total = method_totals.get(Payment.CASH, 0) or 0
    online_total = method_totals.get(Payment.ONLINE, 0) or 0
    grand_total = cash_total + online_total

    active_students = Student.objects.filter(is_active=True)
    total_outstanding = sum((s.amount_due() for s in active_students if s.amount_due() > 0), start=0)

    context = {
        "form": form,
        "range_key": range_key,
        "start": start,
        "end": end,
        "cash_total": cash_total,
        "online_total": online_total,
        "grand_total": grand_total,
        "total_outstanding": total_outstanding,
        "payments": payments.select_related("student").order_by("-payment_date")[:100],
        "payment_count": payments.count(),
    }
    return render(request, "core/balance_sheet.html", context)


# ---------------------------------------------------------------------------
# Email reminders
# ---------------------------------------------------------------------------

@staff_member_required(login_url="login")
def reminder_log_list(request):
    logs = ReminderLog.objects.select_related("student").order_by("-sent_at")
    page_obj = _paginate(request, logs)
    return render(request, "core/reminder_log.html", {"logs": page_obj, "page_obj": page_obj})


@staff_member_required(login_url="login")
def send_reminders_now(request):
    if request.method == "POST":
        cache_key = "send_reminders_now_throttle"
        if cache.get(cache_key):
            messages.warning(request, "Reminders were just triggered — please wait a minute before running again.")
        else:
            cache.set(cache_key, True, timeout=60)
            call_command("send_payment_reminders")
            messages.success(request, "Reminder run complete — check the log below for who was emailed.")
    return redirect("reminder_log")
