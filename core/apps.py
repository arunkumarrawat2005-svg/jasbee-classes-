from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        from . import signals  # noqa: F401 — connects auth-event log receivers
        signals._connect_crud_logging()
        signals._connect_auth_password_logging()

        from . import photos  # noqa: F401 — thumbnailing + orphaned-file cleanup
        photos._connect_photo_signals()
