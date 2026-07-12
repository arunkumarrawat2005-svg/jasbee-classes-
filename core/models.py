from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Sum
from django.utils import timezone

phone_validator = RegexValidator(
    regex=r"^\+?\d{10,14}$",
    message="Enter a valid phone number (10-14 digits, optional leading +).",
)

ALLOWED_PHOTO_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]
MAX_PHOTO_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


def validate_photo_size(file):
    if file.size > MAX_PHOTO_SIZE_BYTES:
        raise ValidationError("Photo must be smaller than 5 MB.")


class Student(models.Model):
    """
    A student record. Only admin/staff users can create or edit these
    (enforced in core/admin.py and core/views.py, not by this model).

    Fee model: each student is enrolled at a fixed total_fee agreed when
    they joined. Payments are recorded against that total over time, and
    the remaining balance (total_fee - total paid) is what's still owed.
    """

    student_id = models.CharField(
        "Student ID",
        max_length=20,
        unique=True,
        help_text="Unique ID, e.g. JC-2026-0001. Auto-generated if left blank.",
        blank=True,
    )
    name = models.CharField("Student name", max_length=150)
    phone_number = models.CharField(max_length=15, validators=[phone_validator])
    father_name = models.CharField("Father's name", max_length=150)
    father_phone_number = models.CharField(
        "Father's phone number", max_length=15, validators=[phone_validator]
    )
    date_of_birth = models.DateField()
    address = models.TextField()
    email = models.EmailField(unique=True)

    total_fee = models.DecimalField(
        "Total fee",
        max_digits=10, decimal_places=2, default=0,
        validators=[MinValueValidator(0)],
        help_text="The fixed total amount this student agreed to pay when they joined.",
    )
    photo = models.ImageField(
        upload_to="student_photos/", blank=True, null=True,
        validators=[FileExtensionValidator(ALLOWED_PHOTO_EXTENSIONS), validate_photo_size],
        help_text="JPG, PNG, or WEBP, up to 5 MB.",
    )

    is_active = models.BooleanField(
        default=True,
        help_text="Unchecked when a student leaves.",
    )
    joined_date = models.DateField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.student_id})"

    def clean(self):
        if self.date_of_birth and self.date_of_birth > timezone.now().date():
            raise ValidationError({"date_of_birth": "Date of birth cannot be in the future."})

    def save(self, *args, **kwargs):
        if not self.student_id:
            self.student_id = self._generate_student_id()
        super().save(*args, **kwargs)

    @staticmethod
    def _generate_student_id():
        year = timezone.now().year
        prefix = f"JC-{year}-"
        last = (
            Student.objects.filter(student_id__startswith=prefix)
            .order_by("-student_id")
            .first()
        )
        next_number = 1
        if last:
            try:
                next_number = int(last.student_id.split("-")[-1]) + 1
            except ValueError:
                pass
        return f"{prefix}{next_number:04d}"

    def total_paid(self):
        return self.payments.aggregate(total=Sum("amount"))["total"] or 0

    def amount_due(self):
        return self.total_fee - self.total_paid()

    def is_fully_paid(self):
        return self.amount_due() <= 0


class Payment(models.Model):
    CASH = "CASH"
    ONLINE = "ONLINE"
    METHOD_CHOICES = [(CASH, "Cash"), (ONLINE, "Online")]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    method = models.CharField(max_length=10, choices=METHOD_CHOICES, default=CASH)
    payment_date = models.DateField(default=timezone.now)
    reference_note = models.CharField(
        max_length=255, blank=True,
        help_text="Transaction ID for online payments, or receipt note for cash.",
    )
    recorded_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="recorded_payments"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-payment_date"]

    def __str__(self):
        return f"{self.student.name} — ₹{self.amount} ({self.get_method_display()}) {self.payment_date}"


class ReminderLog(models.Model):
    """
    Records each time a due-balance reminder email was sent to a student.
    The send_payment_reminders command uses the most recent entry per
    student to enforce a cooldown (REMINDER_INTERVAL_DAYS) so reminders
    go out periodically, not on every single run.
    """

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="reminder_logs")
    amount_due_at_send = models.DecimalField(max_digits=10, decimal_places=2)
    sent_at = models.DateTimeField(auto_now_add=True)
    email_to = models.EmailField()

    class Meta:
        ordering = ["-sent_at"]

    def __str__(self):
        return f"Reminder to {self.student.name} on {self.sent_at:%Y-%m-%d} (due ₹{self.amount_due_at_send})"
