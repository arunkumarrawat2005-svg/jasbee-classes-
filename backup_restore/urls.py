from django.urls import path

from . import views

app_name = "backup_restore"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("create/", views.create_backup_view, name="create"),
    path("history/", views.backup_history, name="history"),
    path("download/<int:pk>/", views.download_backup, name="download"),
    path("validate/<int:pk>/", views.validate_backup_view, name="validate"),
    path("delete/<int:pk>/", views.delete_backup, name="delete"),
    path("upload/", views.upload_backup, name="upload"),
    path("restore/confirm/", views.confirm_restore, name="confirm_restore"),
    path("restore/<int:pk>/", views.restore_from_history, name="restore_from_history"),
    path("scheduler/", views.scheduler_settings, name="scheduler"),
]
