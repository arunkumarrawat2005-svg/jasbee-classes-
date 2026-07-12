from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from .forms import AssignSeatForm
from .models import Seat, SeatAssignment


@staff_member_required(login_url="login")
def seat_map(request):
    # Single query for all seats + their assignment + student in one go —
    # avoids N+1 queries when rendering 80+ seats.
    seats = Seat.objects.select_related("assignment", "assignment__student").all()

    total_seats = seats.count()
    occupied_seats = sum(1 for s in seats if s.is_occupied)
    available_seats = total_seats - occupied_seats
    occupancy_pct = round((occupied_seats / total_seats) * 100, 1) if total_seats else 0

    max_row = max((s.row for s in seats), default=1)
    max_col = max((s.col for s in seats), default=1)

    context = {
        "seats": seats,
        "max_row": max_row,
        "max_col": max_col,
        "total_seats": total_seats,
        "occupied_seats": occupied_seats,
        "available_seats": available_seats,
        "occupancy_pct": occupancy_pct,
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
                # If this student already has a seat elsewhere, free it first —
                # this is what makes "transferring" a student just work.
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
def unassign_seat(request, seat_id):
    seat = get_object_or_404(Seat, pk=seat_id)
    assignment = getattr(seat, "assignment", None)
    if assignment:
        student_name = assignment.student.name
        assignment.delete()
        messages.success(request, f"Freed Seat {seat.seat_number} (was {student_name}).")
    return redirect("seat_map")
