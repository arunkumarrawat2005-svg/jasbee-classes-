from django import forms

from core.models import Student

from .models import SeatAssignment


class StudentChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, student):
        existing = getattr(student, "seat_assignment", None)
        if existing:
            return f"{student.name} ({student.student_id}) — currently Seat {existing.seat.seat_number}"
        return f"{student.name} ({student.student_id})"


class AssignSeatForm(forms.Form):
    student = StudentChoiceField(
        queryset=Student.objects.filter(is_active=True).select_related("seat_assignment__seat"),
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Assign student",
    )
    course = forms.CharField(
        required=False, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Class 10 Science"})
    )
    batch = forms.CharField(
        required=False, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Morning Batch"})
    )
