import csv

from django.contrib import admin
from django.contrib.auth.models import Group
from django.http import HttpResponse

from .models import (
    DueAdjustment, FeeCycle, Payment, ReminderConfiguration, ReminderHistory,
    ReminderRule, ReportLog, Student, SystemSetting
)

admin.site.site_header = "Jasbee Classes Administration"
admin.site.site_title = "Jasbee Classes Admin"
admin.site.index_title = "Manage students, fees & reminders"

try:
    admin.site.unregister(Group)
except Exception:
    pass


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    fields = ("receipt_number", "amount", "method", "payment_date", "fee_cycle", "reference_note")
    readonly_fields = ("receipt_number",)
    ordering = ("-payment_date",)
    max_num = 20


class FeeCycleInline(admin.TabularInline):
    model = FeeCycle
    extra = 0
    fields = ("cycle_start", "cycle_end", "fee_amount", "reminder_enabled", "is_deleted", "due_amount_display")
    readonly_fields = ("due_amount_display",)
    ordering = ("-cycle_start",)

    @admin.display(description="Due (₹)")
    def due_amount_display(self, obj):
        return f"₹{obj.due_amount()}" if obj.pk else "—"


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = (
        "student_id", "name", "phone_number", "father_name", "father_phone_number",
        "is_active", "default_monthly_fee", "amount_paid_display", "amount_due_display",
    )
    list_filter = ("is_active",)
    search_fields = ("student_id", "name", "phone_number", "father_name", "father_phone_number", "email")
    readonly_fields = ("student_id", "created_at", "updated_at")
    inlines = [PaymentInline, FeeCycleInline]

    @admin.display(description="Total Paid (₹)")
    def amount_paid_display(self, obj):
        return f"₹{obj.total_paid()}"

    @admin.display(description="Total Due (₹)")
    def amount_due_display(self, obj):
        return f"₹{obj.amount_due()}"


@admin.register(FeeCycle)
class FeeCycleAdmin(admin.ModelAdmin):
    list_display = ("student", "cycle_start", "cycle_end", "fee_amount", "paid_display", "due_display", "reminder_enabled", "is_deleted")
    list_filter = ("reminder_enabled", "is_deleted")
    search_fields = ("student__name", "student__student_id")
    date_hierarchy = "cycle_start"

    @admin.display(description="Paid (₹)")
    def paid_display(self, obj):
        return f"₹{obj.paid_amount()}"

    @admin.display(description="Due (₹)")
    def due_display(self, obj):
        return f"₹{obj.due_amount()}"


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("receipt_number", "student", "amount", "method", "payment_date", "fee_cycle", "recorded_by")
    list_filter = ("method",)
    search_fields = ("student__name", "student__student_id", "receipt_number", "reference_note")
    date_hierarchy = "payment_date"


@admin.register(DueAdjustment)
class DueAdjustmentAdmin(admin.ModelAdmin):
    list_display = ("student", "amount", "billing_period_display", "adjusted_by", "adjusted_at")
    search_fields = ("student__name", "student__student_id", "reason")
    date_hierarchy = "adjusted_at"


@admin.register(ReminderRule)
class ReminderRuleAdmin(admin.ModelAdmin):
    list_display = ("name", "trigger_type", "days_offset", "is_enabled", "channel", "order")
    list_filter = ("trigger_type", "is_enabled")
    ordering = ("order", "days_offset")


@admin.register(ReminderHistory)
class ReminderHistoryAdmin(admin.ModelAdmin):
    list_display = ("student", "fee_cycle", "rule", "status", "recipient", "scheduled_time")
    list_filter = ("status", "channel")
    search_fields = ("student__name", "recipient")


@admin.register(ReminderConfiguration)
class ReminderConfigurationAdmin(admin.ModelAdmin):
    list_display = ("sender_name", "auto_reminders_enabled", "daily_run_time", "last_run_at")


@admin.register(SystemSetting)
class SystemSettingAdmin(admin.ModelAdmin):
    list_display = ("institute_name", "tagline", "phone", "email", "default_monthly_fee")


@admin.register(ReportLog)
class ReportLogAdmin(admin.ModelAdmin):
    list_display = ("period", "recipients", "status", "sent_at")
    list_filter = ("period", "status")
