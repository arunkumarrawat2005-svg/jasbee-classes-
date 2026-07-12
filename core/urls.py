from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),

    # Students
    path("students/", views.student_list, name="student_list"),
    path("students/add/", views.student_create, name="student_create"),
    path("students/export/", views.export_students, name="export_students"),
    path("students/<str:student_id>/", views.student_detail, name="student_detail"),
    path("students/<str:student_id>/edit/", views.student_edit, name="student_edit"),
    path("students/<str:student_id>/delete/", views.student_delete, name="student_delete"),

    # Payments
    path("payments/", views.payment_list, name="payment_list"),
    path("payments/record/", views.record_payment, name="record_payment"),
    path("payments/<int:payment_id>/edit/", views.payment_edit, name="payment_edit"),
    path("payments/<int:payment_id>/delete/", views.payment_delete, name="payment_delete"),
    path("payments/balance-sheet/", views.balance_sheet, name="balance_sheet"),

    # Reminders
    path("reminders/", views.reminder_log_list, name="reminder_log"),
    path("reminders/send-now/", views.send_reminders_now, name="send_reminders_now"),
]
