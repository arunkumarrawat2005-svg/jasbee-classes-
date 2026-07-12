import csv

from django.contrib import admin
from django.contrib.auth.models import Group
from django.http import HttpResponse

from .models import Payment, ReminderLog, Student

admin.site.site_header = "Jasbee Classes Administration"
admin.site.site_title = "Jasbee Classes Admin"
admin.site.index_title = "Manage students & payments"

# Only superusers manage Groups directly for this project — hide the noise.
admin.site.unregister(Group)


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    fields = ("amount", "method", "payment_date", "reference_note")
    ordering = ("-payment_date",)
    max_num = 15
    verbose_name_plural = "Recent payments (add more from the Payments list)"


@admin.action(description="Export selected students to CSV")
def export_students_csv(modeladmin, request, queryset):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="jasbee_students.csv"'
    writer = csv.writer(response)
    writer.writerow([
        "Student ID", "Name", "Phone", "Father's Name", "Father's Phone",
        "Date of Birth", "Email", "Address", "Total Fee", "Total Paid",
        "Amount Due", "Active", "Joined Date",
    ])
    for s in queryset:
        writer.writerow([
            s.student_id, s.name, s.phone_number, s.father_name, s.father_phone_number,
            s.date_of_birth, s.email, s.address, s.total_fee, s.total_paid(),
            s.amount_due(), "Yes" if s.is_active else "No", s.joined_date,
        ])
    return response


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = (
        "student_id", "name", "phone_number", "father_name", "father_phone_number",
        "is_active", "total_fee", "amount_paid_display", "amount_due_display",
    )
    list_filter = ("is_active",)
    search_fields = (
        "student_id", "name", "phone_number", "father_name",
        "father_phone_number", "email",
    )
    readonly_fields = ("student_id", "created_at", "updated_at")
    inlines = [PaymentInline]
    actions = [export_students_csv]
    fieldsets = (
        ("Identity", {"fields": ("student_id", "name", "photo", "date_of_birth")}),
        ("Contact", {"fields": ("phone_number", "email", "address")}),
        ("Guardian", {"fields": ("father_name", "father_phone_number")}),
        ("Enrollment & fees", {"fields": ("is_active", "joined_date", "total_fee")}),
        ("Timestamps", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    @admin.display(description="Paid")
    def amount_paid_display(self, obj):
        return f"₹{obj.total_paid()}"

    @admin.display(description="Due")
    def amount_due_display(self, obj):
        return f"₹{obj.amount_due()}"


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("student", "amount", "method", "payment_date", "recorded_by")
    list_filter = ("method",)
    search_fields = ("student__name", "student__student_id", "reference_note")
    date_hierarchy = "payment_date"
    autocomplete_fields = ("student",)

    def save_model(self, request, obj, form, change):
        if not obj.recorded_by_id:
            obj.recorded_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(ReminderLog)
class ReminderLogAdmin(admin.ModelAdmin):
    list_display = ("student", "amount_due_at_send", "email_to", "sent_at")
    search_fields = ("student__name",)

    def has_add_permission(self, request):
        return False  # only ever created by the send_payment_reminders command
