from django.db import models
from django.utils import timezone


class AttendanceRecord(models.Model):
    """
    One row per student per calendar day (daily attendance, not per-session
    — confirmed with the institute). This model lives entirely in the
    `attendance` app and only references core.Student by ForeignKey, the
    same pattern the existing `seating` app already uses — it does not
    modify the Student model, its migrations, or any other existing app.

    Course/Batch for filtering and reports come from the student's current
    Seat Assignment (seating.SeatAssignment.course / .batch), per the
    institute's existing setup — there is no separate course/batch field
    on Student itself, so nothing new was added there either.
    """

    PRESENT = "PRESENT"
    ABSENT = "ABSENT"
    STATUS_CHOICES = [(PRESENT, "Present"), (ABSENT, "Absent")]

    student = models.ForeignKey(
        "core.Student", on_delete=models.CASCADE, related_name="attendance_records"
    )
    date = models.DateField(default=timezone.now)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PRESENT)
    marked_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    marked_at = models.DateTimeField(auto_now=True)
    notes = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        unique_together = [("student", "date")]
        ordering = ["-date", "student__name"]
        indexes = [
            models.Index(fields=["date"], name="attendance__date_1a2b3c_idx"),
            models.Index(fields=["student", "date"], name="attendance__student_4d5e6f_idx"),
        ]

    def __str__(self):
        return f"{self.student.name} — {self.date} — {self.get_status_display()}"

    @property
    def course(self):
        """Read-only convenience accessor — not a DB field. For filtering by
        course in a queryset, filter on student__seat_assignment__course
        directly instead of this property."""
        sa = getattr(self.student, "seat_assignment", None)
        return sa.course if sa else ""

    @property
    def batch(self):
        sa = getattr(self.student, "seat_assignment", None)
        return sa.batch if sa else ""
