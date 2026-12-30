from django.urls import path

from . import views

app_name = "attendance"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("mark/", views.mark_attendance, name="mark"),
    path("log/", views.attendance_list, name="list"),
    path("log/export/<str:fmt>/", views.export_list, name="export_list"),
    path("report/monthly/", views.monthly_report, name="monthly_report"),
    path("report/monthly/export/<str:fmt>/", views.export_monthly, name="export_monthly"),
]
