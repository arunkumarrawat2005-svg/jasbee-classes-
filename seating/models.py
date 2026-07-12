from django.db import models


class Seat(models.Model):
    """
    A physical seat position in the classroom, laid out to match the
    provided seat plan. Row/col are grid coordinates used purely for
    rendering the visual map — gaps between seats (aisles) are simply
    coordinates with no Seat row.
    """

    seat_number = models.PositiveIntegerField(unique=True)
    row = models.PositiveIntegerField()
    col = models.PositiveIntegerField()

    class Meta:
        ordering = ["seat_number"]

    def __str__(self):
        return f"Seat {self.seat_number}"

    @property
    def is_occupied(self):
        return hasattr(self, "assignment")


class SeatAssignment(models.Model):
    """
    Links one Seat to one Student. Both sides are OneToOne, so the
    database itself enforces "one student per seat" and "one seat per
    student" — no extra validation logic needed to prevent double-booking.

    This model lives entirely in the `seating` app and only references
    core.Student by ForeignKey/OneToOne; it does not modify the Student
    model or any other part of the existing system.
    """

    seat = models.OneToOneField(Seat, on_delete=models.CASCADE, related_name="assignment")
    student = models.OneToOneField(
        "core.Student", on_delete=models.CASCADE, related_name="seat_assignment"
    )
    course = models.CharField(max_length=100, blank=True)
    batch = models.CharField(max_length=100, blank=True)
    assigned_at = models.DateTimeField(auto_now_add=True)
    assigned_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True
    )

    def __str__(self):
        return f"Seat {self.seat.seat_number} — {self.student.name}"
