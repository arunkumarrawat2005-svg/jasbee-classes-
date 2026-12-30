from django.urls import path

from . import views

urlpatterns = [
    # Dashboard
    path("", views.dashboard, name="dashboard"),

    # Students
    path("students/", views.student_list, name="student_list"),
    path("students/add/", views.student_create, name="student_create"),
    path("students/export/", views.export_students, name="export_students"),
    path("students/<str:student_id>/", views.student_detail, name="student_detail"),
    path("students/<str:student_id>/edit/", views.student_edit, name="student_edit"),
    path("students/<str:student_id>/delete/", views.student_delete, name="student_delete"),
    path("students/<str:student_id>/payment/", views.student_payment_page, name="student_payment_page"),
    path("students/<str:student_id>/fee-cycles/add/", views.fee_cycle_create, name="fee_cycle_create"),
    path("students/<str:student_id>/cancel-due/", views.cancel_due, name="cancel_due"),

    # Fees & Payments
    path("fees/current/", views.current_fees, name="current_fees"),
    path("fees/due/", views.due_payments, name="due_payments"),
    path("fees/cycles/", views.fee_cycles, name="fee_cycles"),
    path("fees/removed-cycles/", views.removed_cycles, name="removed_cycles"),
    path("fees/cycles/<int:cycle_id>/edit/", views.fee_cycle_edit, name="fee_cycle_edit"),
    path("fees/cycles/<int:cycle_id>/toggle-reminder/", views.fee_cycle_toggle_reminder, name="fee_cycle_toggle_reminder"),
    path("fees/cycles/<int:cycle_id>/delete/", views.fee_cycle_delete, name="fee_cycle_delete"),
    path("fees/cycles/<int:cycle_id>/restore/", views.fee_cycle_restore, name="fee_cycle_restore"),
    path("fees/cycles/<int:cycle_id>/purge/", views.fee_cycle_purge, name="fee_cycle_purge"),

    # Backward-compatible fee aliases
    path("students/due/", views.due_payments, name="due_student_list"),
    path("fee-records/<int:record_id>/edit/", views.fee_cycle_edit, name="fee_record_edit"),
    path("fee-records/<int:record_id>/toggle-reminder/", views.fee_cycle_toggle_reminder, name="fee_record_toggle_reminder"),
    path("students/<str:student_id>/fee-records/add/", views.fee_cycle_create, name="fee_record_create"),
    path("due-cancellations/", views.due_cancellation_log, name="due_cancellation_log"),

    # Payments
    path("payments/", views.payment_list, name="payment_list"),
    path("payments/record/", views.record_payment, name="record_payment"),
    path("payments/<int:payment_id>/edit/", views.payment_edit, name="payment_edit"),
    path("payments/<int:payment_id>/delete/", views.payment_delete, name="payment_delete"),
    path("payments/<int:payment_id>/receipt/", views.payment_receipt, name="payment_receipt"),
    path("payments/<int:payment_id>/receipt/pdf/", views.payment_receipt_pdf_view, name="payment_receipt_pdf"),

    # Reports Center
    path("reports/", views.reports_hub, name="reports_hub"),
    path("reports/students/", views.report_students, name="report_students"),
    path("reports/fees/", views.report_fees, name="report_fees"),
    path("reports/balance-sheet/", views.balance_sheet, name="balance_sheet"),
    path("reports/balance-sheet/export/<str:fmt>/", views.balance_sheet_export, name="balance_sheet_export"),
    path("reports/log/", views.report_log_list, name="report_log"),
    path("reports/send-now/", views.send_report_now, name="send_report_now"),

    # Reminders
    path("reminders/log/", views.reminder_log_list, name="reminder_log"),
    path("reminders/send-now/", views.send_reminders_now, name="send_reminders_now"),

    # Settings
    path("settings/reminders/", views.reminder_settings, name="reminder_settings"),
    path("settings/reminders/rules/add/", views.reminder_rule_create, name="reminder_rule_create"),
    path("settings/reminders/rules/<int:rule_id>/edit/", views.reminder_rule_edit, name="reminder_rule_edit"),
    path("settings/reminders/rules/<int:rule_id>/delete/", views.reminder_rule_delete, name="reminder_rule_delete"),
    path("settings/reminders/rules/<int:rule_id>/toggle/", views.reminder_rule_toggle, name="reminder_rule_toggle"),
    path("settings/system/", views.system_settings_view, name="system_settings"),
]
