import datetime

from django import forms

from .models import AttendanceRecord


class AttendanceFilterForm(forms.Form):
    q = forms.CharField(
        required=False, label="Search",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Student name or ID…"})
    )
    course = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Course"})
    )
    batch = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Batch"})
    )
    status = forms.ChoiceField(
        required=False,
        choices=[("", "Any status")] + AttendanceRecord.STATUS_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    date_from = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"class": "form-control", "type": "date"})
    )
    date_to = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"class": "form-control", "type": "date"})
    )


class MonthlyReportForm(forms.Form):
    month = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "month"}),
        help_text="Defaults to the current month if left blank.",
    )
    course = forms.CharField(
        required=False, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Course"})
    )
    batch = forms.CharField(
        required=False, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Batch"})
    )

    def clean_month(self):
        # <input type="month"> posts "YYYY-MM"; DateField needs a full date.
        raw = self.data.get("month")
        if raw:
            try:
                year, month = raw.split("-")
                return datetime.date(int(year), int(month), 1)
            except (ValueError, AttributeError):
                return None
        return None
