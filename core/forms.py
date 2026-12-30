from django import forms
from django.utils import timezone

from .models import (
    DueAdjustment, FeeCycle, Payment, ReminderConfiguration, ReminderRule, Student, SystemSetting
)
from seating.models import Seat, SeatAssignment


class StudentSearchForm(forms.Form):
    q = forms.CharField(
        required=False,
        label="Search Students",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Search name, ID, phone, or seat..."}),
    )
    status = forms.ChoiceField(
        required=False,
        choices=[("", "All Statuses"), ("active", "Active Only"), ("inactive", "Inactive Only")],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    fee_status = forms.ChoiceField(
        required=False,
        choices=[("", "All Fee Statuses"), ("paid", "Paid Only"), ("due", "Due Only"), ("overdue", "Overdue Only")],
        widget=forms.Select(attrs={"class": "form-select"}),
    )


class StudentForm(forms.ModelForm):
    assigned_seat = forms.ModelChoiceField(
        queryset=Seat.objects.all(),
        required=False,
        label="Assign Study-Library Seat (Optional)",
        widget=forms.Select(attrs={"class": "form-select"}),
        empty_label="— No Seat Assigned (Assign Later) —",
    )
    course = forms.CharField(
        required=False,
        max_length=100,
        label="Course / Target Exam",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. UPSC, SSC, Banking, NEET"}),
    )
    batch = forms.CharField(
        required=False,
        max_length=100,
        label="Shift / Timing",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Morning (8 AM - 2 PM), Full Day"}),
    )

    class Meta:
        model = Student
        fields = [
            "name",
            "phone_number",
            "father_name",
            "father_phone_number",
            "date_of_birth",
            "address",
            "email",
            "default_monthly_fee",
            "custom_cycle_days",
            "photo",
            "is_active",
            "joined_date",
            "notes",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Full name"}),
            "phone_number": forms.TextInput(attrs={"class": "form-control", "placeholder": "10-14 digit phone number"}),
            "father_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Father/Guardian full name"}),
            "father_phone_number": forms.TextInput(attrs={"class": "form-control", "placeholder": "Father/Guardian phone number (optional)"}),
            "date_of_birth": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 2, "placeholder": "Residential address"}),
            "email": forms.EmailInput(attrs={"class": "form-control", "placeholder": "student@example.com (optional)"}),
            "default_monthly_fee": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0"}),
            "custom_cycle_days": forms.NumberInput(attrs={"class": "form-control", "min": "1", "placeholder": "Leave blank for 1 month"}),
            "photo": forms.ClearableFileInput(attrs={"class": "form-control d-none", "id": "id_photo_raw"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "joined_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 2, "placeholder": "Optional internal notes..."}),
        }
        help_texts = {
            "default_monthly_fee": "Default fee per cycle for this student. Can be changed for individual cycles anytime.",
            "custom_cycle_days": "Leave blank for standard 1-month cycle (~30 days). Or set custom days (e.g. 7, 90, 365).",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial.setdefault("joined_date", timezone.now().date())
        # Set default monthly fee from system settings if creating new
        if not self.instance.pk and not self.initial.get("default_monthly_fee"):
            setting = SystemSetting.get_solo()
            self.initial["default_monthly_fee"] = setting.default_monthly_fee

        # Populate seat queryset and initial assignment (R05, R13)
        try:
            from seating.models import Seat, SeatAssignment
            assigned_seat_ids = set(SeatAssignment.objects.values_list("seat_id", flat=True))
            if self.instance.pk and hasattr(self.instance, "seat_assignment"):
                curr_assign = self.instance.seat_assignment
                self.initial["assigned_seat"] = curr_assign.seat
                self.initial["course"] = curr_assign.course
                self.initial["batch"] = curr_assign.batch
                # Exclude assigned seats except the student's current seat
                assigned_seat_ids.discard(curr_assign.seat_id)

            self.fields["assigned_seat"].queryset = Seat.objects.exclude(
                id__in=assigned_seat_ids
            ).order_by("seat_number")
        except Exception:
            pass

        for name, field in self.fields.items():
            if name not in ("is_active", "notes", "father_phone_number", "email", "custom_cycle_days", "assigned_seat", "course", "batch") and field.required:
                field.widget.attrs["required"] = "required"

    def clean_phone_number(self):
        phone = self.cleaned_data.get("phone_number", "").strip()
        if not phone:
            return phone
        qs = Student.objects.filter(phone_number=phone)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        existing = qs.first()
        if existing:
            raise forms.ValidationError(
                f"Duplicate contact number! This phone number ({phone}) is already registered to "
                f"student '{existing.name}' (ID: {existing.student_id}). Each student must have a unique phone number."
            )
        return phone


class PaymentSearchForm(forms.Form):
    q = forms.CharField(
        required=False,
        label="Search Payments",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Student name, ID, receipt, or note..."}),
    )
    method = forms.ChoiceField(
        required=False,
        choices=[("", "All Methods")] + list(Payment.METHOD_CHOICES),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    date_from = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    date_to = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )


class PaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["student", "fee_cycle", "amount", "method", "payment_date", "reference_note"]
        widgets = {
            "student": forms.Select(attrs={"class": "form-select", "id": "id_student_select"}),
            "fee_cycle": forms.Select(attrs={"class": "form-select", "id": "id_fee_cycle_select"}),
            "amount": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0.01"}),
            "method": forms.Select(attrs={"class": "form-select"}),
            "payment_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "reference_note": forms.TextInput(attrs={"class": "form-control", "placeholder": "Transaction ID, cheque no., or receipt note"}),
        }

    def __init__(self, *args, **kwargs):
        student = kwargs.pop("student", None)
        super().__init__(*args, **kwargs)
        self.student = student
        self.initial.setdefault("payment_date", timezone.now().date())
        if student:
            self.fields["student"].initial = student
            self.fields["student"].required = False
            self.fields["student"].widget = forms.HiddenInput()
            self.fields["fee_cycle"].queryset = student.fee_cycles.filter(is_deleted=False).order_by("cycle_start")
            self.fields["fee_cycle"].empty_label = "Auto-allocate to oldest outstanding cycle"
        elif "student" in self.initial:
            s_obj = self.initial["student"]
            self.fields["fee_cycle"].queryset = s_obj.fee_cycles.filter(is_deleted=False).order_by("cycle_start")
            self.fields["fee_cycle"].empty_label = "Auto-allocate to oldest outstanding cycle"
        else:
            self.fields["fee_cycle"].queryset = FeeCycle.objects.filter(is_deleted=False).order_by("-cycle_start")
            self.fields["fee_cycle"].empty_label = "Auto-allocate to oldest outstanding cycle"

    def clean(self):
        cleaned_data = super().clean()
        if self.student and not cleaned_data.get("student"):
            cleaned_data["student"] = self.student
        return cleaned_data


class FeeCycleForm(forms.ModelForm):
    class Meta:
        model = FeeCycle
        fields = [
            "cycle_start",
            "cycle_end",
            "fee_amount",
            "discount_type",
            "discount_value",
            "reminder_enabled",
            "notes",
        ]
        widgets = {
            "cycle_start": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "cycle_end": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "fee_amount": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0"}),
            "discount_type": forms.Select(attrs={"class": "form-select", "id": "id_discount_type"}),
            "discount_value": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0", "placeholder": "0.00", "id": "id_discount_value"}),
            "reminder_enabled": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "notes": forms.TextInput(attrs={"class": "form-control", "placeholder": "Optional note (e.g. discount applied, special rate)"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            self.initial.setdefault("cycle_start", timezone.now().date())


# Backward-compatible alias
FeeRecordForm = FeeCycleForm
FeeRecordPaymentForm = PaymentForm


class DueAdjustmentForm(forms.ModelForm):
    class Meta:
        model = DueAdjustment
        fields = ["amount", "reason", "remarks"]
        widgets = {
            "amount": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0.01"}),
            "reason": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "e.g. Scholarship concession, special administrative waiver, hardship discount...",
            }),
            "remarks": forms.TextInput(attrs={"class": "form-control", "placeholder": "Optional reference or notes"}),
        }

    def clean_reason(self):
        reason = self.cleaned_data.get("reason", "").strip()
        if not reason:
            raise forms.ValidationError("A clear reason is required to record a due adjustment/waiver.")
        return reason


# Backward-compatible alias
DueCancellationForm = DueAdjustmentForm


class ReminderRuleForm(forms.ModelForm):
    class Meta:
        model = ReminderRule
        fields = ["name", "trigger_type", "days_offset", "is_enabled", "channel", "message_template", "order"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. 5 Days Before Due Date"}),
            "trigger_type": forms.Select(attrs={"class": "form-select"}),
            "days_offset": forms.NumberInput(attrs={"class": "form-control", "min": "0"}),
            "is_enabled": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "channel": forms.Select(attrs={"class": "form-select"}),
            "message_template": forms.Textarea(attrs={"class": "form-control font-monospace", "rows": 8}),
            "order": forms.NumberInput(attrs={"class": "form-control", "min": "0"}),
        }


class ReminderConfigForm(forms.ModelForm):
    class Meta:
        model = ReminderConfiguration
        fields = ["auto_reminders_enabled", "daily_run_time", "sender_name", "sender_email"]
        widgets = {
            "auto_reminders_enabled": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "daily_run_time": forms.TimeInput(attrs={"class": "form-control", "type": "time"}),
            "sender_name": forms.TextInput(attrs={"class": "form-control"}),
            "sender_email": forms.EmailInput(attrs={"class": "form-control", "placeholder": "Optional sender email address"}),
        }


class SystemSettingForm(forms.ModelForm):
    class Meta:
        model = SystemSetting
        fields = [
            "institute_name",
            "tagline",
            "logo",
            "phone",
            "email",
            "address",
            "default_monthly_fee",
            "currency_symbol",
        ]
        widgets = {
            "institute_name": forms.TextInput(attrs={"class": "form-control"}),
            "tagline": forms.TextInput(attrs={"class": "form-control"}),
            "logo": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "default_monthly_fee": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0"}),
            "currency_symbol": forms.TextInput(attrs={"class": "form-control"}),
        }


class BalanceSheetFilterForm(forms.Form):
    RANGE_CHOICES = [
        ("this_month", "This Month"),
        ("last_month", "Last Month"),
        ("this_year", "This Year"),
        ("all_time", "All Time"),
        ("custom", "Custom Range"),
    ]
    range = forms.ChoiceField(
        choices=RANGE_CHOICES,
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    date_from = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    date_to = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
