import calendar
import datetime
from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Sum
from django.utils import timezone

from .security_utils import ALLOWED_IMAGE_EXTENSIONS, MAX_IMAGE_SIZE_BYTES, validate_image_file

phone_validator = RegexValidator(
    regex=r"^\+?\d{10,14}$",
    message="Enter a valid phone number (10-14 digits, optional leading +).",
)

ALLOWED_PHOTO_EXTENSIONS = ALLOWED_IMAGE_EXTENSIONS
MAX_PHOTO_SIZE_BYTES = MAX_IMAGE_SIZE_BYTES


def validate_photo_size(file):
    if file.size > MAX_PHOTO_SIZE_BYTES:
        raise ValidationError("Photo must be smaller than 5 MB.")


def compute_cycle_dates(start_date, custom_days=None):
    """
    Computes (cycle_start, cycle_end) where cycle_end is the last day of the billing period.
    Default is 1 calendar month cycle (e.g. 15 Aug -> 14 Sep).
    If custom_days is provided (e.g. 30, 90, etc.), cycle_end is start_date + timedelta(days=custom_days - 1).
    """
    if custom_days and custom_days > 0:
        end_date = start_date + datetime.timedelta(days=custom_days - 1)
        return start_date, end_date

    # Standard 1 month cycle:
    month = start_date.month + 1
    year = start_date.year
    if month > 12:
        month = 1
        year += 1
    last_day_of_next_month = calendar.monthrange(year, month)[1]
    target_day = min(start_date.day, last_day_of_next_month)
    next_month_same_day = start_date.replace(year=year, month=month, day=target_day)
    end_date = next_month_same_day - datetime.timedelta(days=1)
    return start_date, end_date


def add_one_cycle(start_date, custom_days=None):
    """Returns the start date of the subsequent cycle."""
    if custom_days and custom_days > 0:
        return start_date + datetime.timedelta(days=custom_days)
    month = start_date.month + 1
    year = start_date.year
    if month > 12:
        month = 1
        year += 1
    last_day = calendar.monthrange(year, month)[1]
    return start_date.replace(year=year, month=month, day=min(start_date.day, last_day))


# ---------------------------------------------------------------------------
# Student Model
# ---------------------------------------------------------------------------

class Student(models.Model):
    """
    Complete student profile.
    Maintains historical FeeCycle records anchored by admission date (joined_date).
    Email is optional. Inactive students are kept for historical integrity.
    """

    student_id = models.CharField(
        "Student ID",
        max_length=20,
        unique=True,
        blank=True,
        help_text="Unique ID (e.g. JC-2026-0001). Auto-generated if left blank.",
    )
    name = models.CharField("Student Name", max_length=150)
    phone_number = models.CharField("Phone Number", max_length=15, validators=[phone_validator])
    father_name = models.CharField("Father/Guardian Name", max_length=150)
    father_phone_number = models.CharField(
        "Father/Guardian Phone",
        max_length=15,
        blank=True,
        default="",
        validators=[phone_validator],
    )
    date_of_birth = models.DateField("Date of Birth")
    address = models.TextField("Address")
    email = models.EmailField("Email (Optional)", unique=True, blank=True, null=True)

    # Standard default monthly fee used as default when creating new cycles
    default_monthly_fee = models.DecimalField(
        "Monthly Fee (₹)",
        max_digits=10,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        help_text="Default fee per cycle for this student. Can be adjusted per cycle anytime.",
    )
    custom_cycle_days = models.PositiveIntegerField(
        "Custom Cycle Length (Days)",
        null=True,
        blank=True,
        help_text="Leave blank for standard 1-month cycle. Set e.g. 7 (weekly), 90 (quarterly), 365 (yearly).",
    )
    photo = models.ImageField(
        upload_to="student_photos/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(ALLOWED_PHOTO_EXTENSIONS), validate_photo_size, validate_image_file],
        help_text="JPG, PNG, or WEBP, up to 5 MB.",
    )
    photo_thumbnail = models.ImageField(
        upload_to="student_photos/thumbnails/",
        blank=True,
        null=True,
        editable=False,
    )

    is_active = models.BooleanField(
        "Active Status",
        default=True,
        help_text="Uncheck when student leaves. Historical records are preserved.",
    )
    joined_date = models.DateField("Admission Date", default=timezone.now)
    notes = models.TextField("Notes / Remarks", blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Student"
        verbose_name_plural = "Students"

    def __str__(self):
        return f"{self.name} ({self.student_id})"

    def clean(self):
        if self.date_of_birth and self.date_of_birth > timezone.now().date():
            raise ValidationError({"date_of_birth": "Date of birth cannot be in the future."})

    def save(self, *args, **kwargs):
        if not self.email:
            self.email = None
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

    # -- Fee Cycle & Financial Helpers --------------------------------------

    def fee_cycles_qs(self, include_deleted=False):
        qs = self.fee_cycles.all()
        if not include_deleted:
            qs = qs.filter(is_deleted=False)
        return qs.order_by("cycle_start")

    def current_fee_cycle(self):
        """Most recent non-deleted billing cycle."""
        return self.fee_cycles.filter(is_deleted=False).order_by("-cycle_start").first()

    def current_monthly_fee(self):
        cycle = self.current_fee_cycle()
        return cycle.fee_amount if cycle else self.default_monthly_fee

    def due_fee_cycles(self):
        """All non-deleted fee cycles with remaining balance, oldest first."""
        return [c for c in self.fee_cycles_qs() if c.due_amount() > 0]

    def has_due(self):
        return len(self.due_fee_cycles()) > 0

    def is_fee_due(self):
        return self.has_due()

    def current_cycle_due(self):
        """Due amount for the most recent active cycle."""
        current = self.current_fee_cycle()
        return current.due_amount() if current else 0

    def previous_outstanding_due(self):
        """Sum of due amounts from all cycles prior to the current cycle."""
        current = self.current_fee_cycle()
        if not current:
            return 0
        prev_cycles = self.fee_cycles.filter(is_deleted=False, cycle_start__lt=current.cycle_start)
        return sum((c.due_amount() for c in prev_cycles), 0)

    def total_outstanding_due(self):
        """Total due across all active cycles."""
        return sum((c.due_amount() for c in self.due_fee_cycles()), 0)

    def amount_due(self):
        """Standard accessor for total outstanding due."""
        return self.total_outstanding_due()

    def total_paid(self):
        """Sum of all recorded payments."""
        return self.payments.aggregate(total=Sum("amount"))["total"] or 0

    def total_waived(self):
        """Sum of all due adjustments."""
        return self.due_adjustments.aggregate(total=Sum("amount"))["total"] or 0

    def total_fee_amount(self):
        """Sum of fee amounts across all non-deleted cycles."""
        return self.fee_cycles.filter(is_deleted=False).aggregate(total=Sum("fee_amount"))["total"] or 0

    def is_fully_paid(self):
        return self.total_outstanding_due() <= 0

    PAID = "PAID"
    DUE = "DUE"
    OVERDUE = "OVERDUE"

    @property
    def payment_status(self):
        if self.total_outstanding_due() <= 0:
            return self.PAID
        today = timezone.now().date()
        if any(c.cycle_end < today for c in self.due_fee_cycles()):
            return self.OVERDUE
        return self.DUE

    def get_payment_status_display(self):
        status = self.payment_status
        if status == self.PAID:
            return "Paid"
        elif status == self.OVERDUE:
            return "Overdue"
        return "Due"

    @property
    def current_seat(self):
        assignment = getattr(self, "seat_assignment", None)
        return assignment.seat if assignment else None

    @property
    def current_seat_number(self):
        seat = self.current_seat
        return f"Seat #{seat.seat_number}" if seat else "—"

    def generate_cycles_up_to_today(self):
        """
        Generates all recurring cycles from joined_date up to today (R02, R20).
        Existing cycles are preserved. Subsequent cycles use default_monthly_fee
        without inheriting temporary discounts (R04).
        """
        today = timezone.now().date()
        if not self.joined_date:
            self.joined_date = today

        existing_starts = set(self.fee_cycles.filter(is_deleted=False).values_list("cycle_start", flat=True))

        cur_start = self.joined_date
        created_cycles = []

        while cur_start <= today:
            cur_start_date, cur_end_date = compute_cycle_dates(cur_start, self.custom_cycle_days)
            if cur_start not in existing_starts:
                cycle = FeeCycle.objects.create(
                    student=self,
                    cycle_start=cur_start,
                    cycle_end=cur_end_date,
                    fee_amount=self.default_monthly_fee,
                    discount_type=FeeCycle.NONE,
                    discount_value=Decimal("0.00"),
                    reminder_enabled=True,
                )
                created_cycles.append(cycle)
                existing_starts.add(cur_start)
            cur_start = add_one_cycle(cur_start, self.custom_cycle_days)

        return created_cycles

    def next_cycle_start(self):
        """Start date for the next fee cycle."""
        last = self.current_fee_cycle()
        anchor = last.cycle_start if last else self.joined_date
        return add_one_cycle(anchor, self.custom_cycle_days)

    def last_payment_date(self):
        return self.payments.order_by("-payment_date").values_list("payment_date", flat=True).first()

    def has_waived_dues(self):
        return self.due_adjustments.exists()


# ---------------------------------------------------------------------------
# Fee Cycle Model
# ---------------------------------------------------------------------------

class FeeCycle(models.Model):
    """
    Every billing period has its own permanent, immutable FeeCycle record.
    Preserves fee amount, date span, and payments for that specific period.
    Soft-deleted cycles have is_deleted=True and can be recovered or purged.
    """

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="fee_cycles")
    cycle_start = models.DateField(help_text="First day of billing cycle.")
    cycle_end = models.DateField(help_text="Last day / due date of billing cycle.")
    fee_amount = models.DecimalField(
        "Fee Amount (₹)",
        max_digits=10,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
    )
    NONE = "NONE"
    PERCENTAGE = "PERCENTAGE"
    FIXED = "FIXED"
    DISCOUNT_TYPE_CHOICES = [
        (NONE, "No Discount"),
        (PERCENTAGE, "Percentage (%)"),
        (FIXED, "Fixed Amount (₹)"),
    ]

    discount_type = models.CharField(
        "Discount Type",
        max_length=20,
        choices=DISCOUNT_TYPE_CHOICES,
        default=NONE,
    )
    discount_value = models.DecimalField(
        "Discount Value",
        max_digits=10,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        help_text="Enter discount percentage (e.g. 20) or fixed amount (e.g. 200).",
    )
    reminder_enabled = models.BooleanField(
        "Reminder Enabled",
        default=True,
        help_text="Uncheck to silence reminders for this cycle without clearing due amount.",
    )
    is_deleted = models.BooleanField(
        "Removed / Soft Deleted",
        default=False,
        help_text="Soft deleted cycles are moved to Removed Cycles and excluded from active operations.",
    )
    deleted_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-cycle_start"]
        unique_together = [("student", "cycle_start")]
        verbose_name = "Fee Cycle"
        verbose_name_plural = "Fee Cycles"
        indexes = [
            models.Index(fields=["student", "is_deleted", "-cycle_start"], name="core_feecyc_student_b5b9f7_idx"),
            models.Index(fields=["cycle_start", "cycle_end"], name="core_feecyc_cycle_s_1f7253_idx"),
        ]

    def __str__(self):
        return f"{self.student.name} — {self.cycle_start:%d %b %Y} to {self.cycle_end:%d %b %Y} (₹{self.fee_amount})"

    def save(self, *args, **kwargs):
        if not self.cycle_end:
            _, end_date = compute_cycle_dates(self.cycle_start, self.student.custom_cycle_days)
            self.cycle_end = end_date
        super().save(*args, **kwargs)

    @property
    def discount_amount(self):
        """Calculates discount amount in rupees for this specific cycle."""
        if self.discount_type == self.PERCENTAGE and self.discount_value > 0:
            return (self.fee_amount * (self.discount_value / Decimal("100"))).quantize(Decimal("0.01"))
        elif self.discount_type == self.FIXED and self.discount_value > 0:
            return min(self.discount_value, self.fee_amount)
        return Decimal("0.00")

    @property
    def payable_amount(self):
        """Net payable amount after cycle-specific discount."""
        return max(self.fee_amount - self.discount_amount, Decimal("0.00"))

    def paid_amount(self):
        return self.payments.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

    def adjusted_amount(self):
        return self.adjustments.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

    def due_amount(self):
        return max(self.payable_amount - self.paid_amount() - self.adjusted_amount(), Decimal("0.00"))

    @property
    def is_paid(self):
        return self.due_amount() <= 0

    @property
    def is_overdue(self):
        return self.due_amount() > 0 and timezone.now().date() > self.cycle_end

    @property
    def financial_status(self):
        if self.is_paid:
            return "PAID"
        elif self.is_overdue:
            return "OVERDUE"
        return "DUE"

    def get_financial_status_display(self):
        status = self.financial_status
        if status == "PAID":
            return "Paid"
        elif status == "OVERDUE":
            return "Overdue"
        return "Due"


# ---------------------------------------------------------------------------
# Payment Model
# ---------------------------------------------------------------------------

class Payment(models.Model):
    """
    Separate, immutable payment record linked to Student and optionally FeeCycle.
    """

    CASH = "CASH"
    ONLINE = "ONLINE"
    METHOD_CHOICES = [(CASH, "Cash"), (ONLINE, "Online")]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="payments")
    fee_cycle = models.ForeignKey(
        FeeCycle,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="payments",
        help_text="Fee cycle this payment is allocated to.",
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    method = models.CharField(max_length=10, choices=METHOD_CHOICES, default=CASH)
    payment_date = models.DateField(default=timezone.now)
    reference_note = models.CharField(
        max_length=255,
        blank=True,
        help_text="Transaction ID for online payment or receipt note.",
    )
    receipt_number = models.CharField(max_length=50, blank=True, null=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_payments",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-payment_date", "-created_at"]
        indexes = [
            models.Index(fields=["payment_date"]),
            models.Index(fields=["student", "payment_date"]),
        ]

    def __str__(self):
        return f"{self.student.name} — ₹{self.amount} ({self.get_method_display()}) on {self.payment_date}"

    def save(self, *args, **kwargs):
        if not self.receipt_number:
            self.receipt_number = self._generate_receipt_number()
        super().save(*args, **kwargs)

    @staticmethod
    def _generate_receipt_number():
        today_str = timezone.now().strftime("%Y%m%d")
        prefix = f"REC-{today_str}-"
        last = Payment.objects.filter(receipt_number__startswith=prefix).order_by("-receipt_number").first()
        next_num = 1
        if last and last.receipt_number:
            try:
                next_num = int(last.receipt_number.split("-")[-1]) + 1
            except ValueError:
                pass
        return f"{prefix}{next_num:04d}"


# ---------------------------------------------------------------------------
# Due Adjustment Model (Waived Dues)
# ---------------------------------------------------------------------------

class DueAdjustment(models.Model):
    """
    Audited fee adjustment or waiver (e.g. Scholarship, concession, administrative clearance).
    Does not fake payments or alter payment history.
    """

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="due_adjustments")
    fee_cycle = models.ForeignKey(
        FeeCycle,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="adjustments",
        help_text="Billing cycle this adjustment is applied to.",
    )
    amount = models.DecimalField("Adjustment Amount (₹)", max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    reason = models.TextField(help_text="Required reason for waiving or adjusting the due amount.")
    remarks = models.CharField(max_length=255, blank=True, help_text="Optional remarks.")
    adjusted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    adjusted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-adjusted_at"]
        permissions = [("cancel_due", "Can waive or adjust a student's outstanding due")]

    def __str__(self):
        return f"₹{self.amount} waived for {self.student.name} on {self.adjusted_at:%Y-%m-%d}"

    @property
    def billing_period_display(self):
        if self.fee_cycle:
            return f"{self.fee_cycle.cycle_start:%d %b %Y} to {self.fee_cycle.cycle_end:%d %b %Y}"
        return "General Fee Waiver"


# ---------------------------------------------------------------------------
# Configurable Reminder Engine Models
# ---------------------------------------------------------------------------

class ReminderConfiguration(models.Model):
    """Singleton configuration for automated reminder processing."""

    auto_reminders_enabled = models.BooleanField("Automatic Reminders", default=True)
    daily_run_time = models.TimeField("Daily Check Time", default="09:00")
    sender_name = models.CharField("Sender Name", max_length=100, default="Jasbee Classes")
    sender_email = models.EmailField("Sender Email", blank=True, default="")
    last_run_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Reminder Settings"
        verbose_name_plural = "Reminder Settings"

    def __str__(self):
        status = "Active" if self.auto_reminders_enabled else "Disabled"
        return f"Reminder Settings ({status})"

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class ReminderRule(models.Model):
    """
    Configurable reminder rules for fee cycles.
    Triggers: BEFORE_DUE (e.g. 7 days before), ON_DUE_DATE (0 days), AFTER_DUE (e.g. 3 days after).
    """

    BEFORE_DUE = "BEFORE_DUE"
    ON_DUE_DATE = "ON_DUE_DATE"
    AFTER_DUE = "AFTER_DUE"
    TRIGGER_CHOICES = [
        (BEFORE_DUE, "Before Due Date"),
        (ON_DUE_DATE, "On Due Date"),
        (AFTER_DUE, "After Due Date (Overdue)"),
    ]

    name = models.CharField("Rule Name", max_length=100)
    trigger_type = models.CharField("Trigger Condition", max_length=20, choices=TRIGGER_CHOICES, default=BEFORE_DUE)
    days_offset = models.PositiveIntegerField(
        "Days Offset",
        default=0,
        help_text="Number of days before or after due date (0 for on due date).",
    )
    is_enabled = models.BooleanField("Enabled", default=True)
    channel = models.CharField("Channel", max_length=20, default="EMAIL", choices=[("EMAIL", "Email")])
    message_template = models.TextField(
        "Message Template",
        help_text=(
            "Supported placeholders: {{student_name}}, {{fee_amount}}, {{paid_amount}}, "
            "{{due_amount}}, {{due_date}}, {{cycle_start}}, {{cycle_end}}, {{institute_name}}"
        ),
    )
    order = models.PositiveIntegerField("Display Order", default=0)

    class Meta:
        ordering = ["order", "days_offset", "id"]
        verbose_name = "Reminder Rule"
        verbose_name_plural = "Reminder Rules"

    def __str__(self):
        state = "Enabled" if self.is_enabled else "Disabled"
        return f"{self.name} ({self.get_trigger_type_display()} - {self.days_offset}d) [{state}]"

    def target_date_for_cycle(self, fee_cycle):
        """Calculates the specific calendar date this rule triggers for a given fee cycle."""
        due_date = fee_cycle.cycle_end
        if self.trigger_type == self.BEFORE_DUE:
            return due_date - datetime.timedelta(days=self.days_offset)
        elif self.trigger_type == self.AFTER_DUE:
            return due_date + datetime.timedelta(days=self.days_offset)
        return due_date  # ON_DUE_DATE


class ReminderHistory(models.Model):
    """
    Audited log for every reminder attempt.
    Status: SCHEDULED, SENT, FAILED, SKIPPED (e.g. no email on file).
    """

    SCHEDULED = "SCHEDULED"
    SENT = "SENT"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
    STATUS_CHOICES = [
        (SCHEDULED, "Scheduled"),
        (SENT, "Sent"),
        (FAILED, "Failed"),
        (SKIPPED, "Skipped"),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="reminder_histories")
    fee_cycle = models.ForeignKey(
        FeeCycle,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="reminder_histories",
    )
    rule = models.ForeignKey(
        ReminderRule,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="histories",
    )
    channel = models.CharField(max_length=20, default="EMAIL")
    recipient = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=SENT)
    scheduled_time = models.DateTimeField(default=timezone.now)
    sent_time = models.DateTimeField(null=True, blank=True)
    amount_due_at_send = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    error_message = models.TextField(blank=True, default="")
    message_content = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["fee_cycle", "rule", "status"], name="core_remind_fee_cyc_3e1a84_idx"),
            models.Index(fields=["student", "-created_at"], name="core_remind_student_1c89f5_idx"),
        ]

    def __str__(self):
        return f"Reminder to {self.student.name} ({self.get_status_display()}) at {self.created_at:%Y-%m-%d %H:%M}"


# ---------------------------------------------------------------------------
# Report Log Model
# ---------------------------------------------------------------------------

class ReportLog(models.Model):
    """Log of automated / manual balance sheet and payment report exports."""

    DAILY, WEEKLY, MONTHLY, MANUAL = "DAILY", "WEEKLY", "MONTHLY", "MANUAL"
    PERIOD_CHOICES = [(DAILY, "Daily"), (WEEKLY, "Weekly"), (MONTHLY, "Monthly"), (MANUAL, "Manual")]
    SENT, FAILED = "SENT", "FAILED"
    STATUS_CHOICES = [(SENT, "Sent"), (FAILED, "Failed")]

    period = models.CharField(max_length=10, choices=PERIOD_CHOICES)
    recipients = models.CharField(max_length=500, help_text="Comma-separated email addresses.")
    sent_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=SENT)
    error_message = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-sent_at"]

    def __str__(self):
        return f"{self.get_period_display()} report to {self.recipients} on {self.sent_at:%Y-%m-%d}"


# ---------------------------------------------------------------------------
# System Settings Model
# ---------------------------------------------------------------------------

class SystemSetting(models.Model):
    """General institute profile and billing defaults."""

    institute_name = models.CharField("Institute Name", max_length=200, default="Jasbee Classes")
    tagline = models.CharField("Tagline / Subtitle", max_length=200, blank=True, default="Study Library & Coaching Center")
    logo = models.ImageField(
        "Institute Logo",
        upload_to="branding/",
        null=True,
        blank=True,
        validators=[FileExtensionValidator(ALLOWED_IMAGE_EXTENSIONS), validate_photo_size, validate_image_file],
        help_text="JPG, PNG, or WEBP, up to 5 MB.",
    )
    phone = models.CharField("Contact Phone", max_length=50, blank=True, default="")
    email = models.EmailField("Contact Email", blank=True, default="")
    address = models.TextField("Address", blank=True, default="")
    default_monthly_fee = models.DecimalField("Default Monthly Fee (₹)", max_digits=10, decimal_places=2, default=1500)
    currency_symbol = models.CharField("Currency Symbol", max_length=10, default="₹")

    class Meta:
        verbose_name = "System Settings"
        verbose_name_plural = "System Settings"

    def __str__(self):
        return self.institute_name

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(
            pk=1,
            defaults={
                "institute_name": "Jasbee Classes",
                "tagline": "Study Library & Coaching Center",
            },
        )
        return obj


# ---------------------------------------------------------------------------
# Backward Compatibility Aliases
# ---------------------------------------------------------------------------
MonthlyFeeRecord = FeeCycle
DueCancellation = DueAdjustment
ReminderLog = ReminderHistory
