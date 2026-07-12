from django import forms
from django.utils import timezone

from .models import Payment, Student


class StudentSearchForm(forms.Form):
    q = forms.CharField(required=False, label="Search students", widget=forms.TextInput(
        attrs={"class": "form-control", "placeholder": "Name, Student ID or phone…"}
    ))
    status = forms.ChoiceField(
        required=False,
        choices=[("", "All statuses"), ("active", "Active only"), ("inactive", "Inactive only")],
        widget=forms.Select(attrs={"class": "form-select"}),
    )


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = [
            "name", "phone_number", "father_name", "father_phone_number",
            "date_of_birth", "address", "email", "total_fee", "photo",
            "is_active", "joined_date",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Full name"}),
            "phone_number": forms.TextInput(attrs={"class": "form-control", "placeholder": "10-digit phone number"}),
            "father_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Father's full name"}),
            "father_phone_number": forms.TextInput(attrs={"class": "form-control", "placeholder": "Father's phone number"}),
            "date_of_birth": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "email": forms.EmailInput(attrs={"class": "form-control", "placeholder": "student@example.com"}),
            "total_fee": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0"}),
            "photo": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "joined_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        }
        help_texts = {
            "total_fee": "The fixed total amount this student agreed to pay.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial.setdefault("joined_date", timezone.now().date())
        for name, field in self.fields.items():
            if name != "is_active" and field.required:
                field.widget.attrs["required"] = "required"


class PaymentSearchForm(forms.Form):
    q = forms.CharField(required=False, label="Search payments", widget=forms.TextInput(
        attrs={"class": "form-control", "placeholder": "Student name, ID, or note…"}
    ))
    method = forms.ChoiceField(
        required=False,
        choices=[("", "Both methods")] + list(Payment.METHOD_CHOICES),
        widget=forms.Select(attrs={"class": "form-select"}),
    )


class PaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["student", "amount", "method", "payment_date", "reference_note"]
        widgets = {
            "student": forms.Select(attrs={"class": "form-select"}),
            "amount": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0"}),
            "method": forms.Select(attrs={"class": "form-select"}),
            "payment_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "reference_note": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial.setdefault("payment_date", timezone.now().date())


class BalanceSheetFilterForm(forms.Form):
    RANGE_CHOICES = [
        ("this_month", "This month"),
        ("last_month", "Last month"),
        ("this_year", "This year"),
        ("all_time", "All time"),
    ]
    range = forms.ChoiceField(
        choices=RANGE_CHOICES, required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
