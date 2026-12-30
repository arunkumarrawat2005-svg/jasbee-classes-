from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from core.media_views import serve_protected_media

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(template_name="registration/login.html"),
        name="login",
    ),
    path(
        "accounts/logout/",
        auth_views.LogoutView.as_view(),
        name="logout",
    ),
    path(
        "accounts/password_change/",
        auth_views.PasswordChangeView.as_view(template_name="registration/password_change.html"),
        name="password_change",
    ),
    path(
        "accounts/password_change/done/",
        auth_views.PasswordChangeDoneView.as_view(template_name="registration/password_change_done.html"),
        name="password_change_done",
    ),
    path("media/<path:rel_path>", serve_protected_media, name="protected_media"),
    path("", include("core.urls")),
    path("seats/", include("seating.urls")),
    path("backup-restore/", include("backup_restore.urls")),
    path("attendance/", include("attendance.urls")),
]
