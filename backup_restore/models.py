from django.conf import settings
from django.db import models


def format_size_display(size_bytes):
    if size_bytes is None:
        return "0 B"
    size = float(size_bytes)
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024.0:
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} TB"


class BackupRecord(models.Model):
    """One row per backup ZIP that has been created or uploaded."""

    STATUS_CHOICES = [
        ("IN_PROGRESS", "In Progress"),
        ("SUCCESS", "Success"),
        ("FAILED", "Failed"),
    ]
    TYPE_CHOICES = [
        ("MANUAL", "Manual"),
        ("SCHEDULED", "Scheduled"),
        ("PRE_RESTORE", "Pre-Restore Safety Snapshot"),
        ("UPLOADED", "Uploaded"),
    ]

    filename = models.CharField(max_length=255)
    file_path = models.CharField(max_length=1000)
    size_bytes = models.BigIntegerField(default=0)
    database_size_bytes = models.BigIntegerField(default=0)
    media_size_bytes = models.BigIntegerField(default=0)
    backup_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="MANUAL")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="IN_PROGRESS")
    checksum_sha256 = models.CharField(max_length=64, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(auto_now_add=True)
    error_message = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Backup Record"
        verbose_name_plural = "Backup Records"

    def __str__(self):
        return f"{self.filename} ({self.status})"

    @property
    def size_display(self):
        return format_size_display(self.size_bytes)

    @property
    def db_size_display(self):
        return format_size_display(self.database_size_bytes)

    @property
    def media_size_display(self):
        return format_size_display(self.media_size_bytes)


class RestoreRecord(models.Model):
    """One row per restore attempt."""

    STATUS_CHOICES = [
        ("IN_PROGRESS", "In Progress"),
        ("SUCCESS", "Success"),
        ("FAILED", "Failed"),
    ]

    source_backup = models.ForeignKey(
        BackupRecord, null=True, blank=True, on_delete=models.SET_NULL
    )
    uploaded_filename = models.CharField(max_length=255, blank=True, default="")
    restored_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    restored_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="IN_PROGRESS")
    safety_backup_path = models.CharField(max_length=1000, blank=True, default="")
    notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-restored_at"]
        verbose_name = "Restore Record"
        verbose_name_plural = "Restore Records"

    def __str__(self):
        return f"Restore #{self.pk} ({self.status}) on {self.restored_at:%Y-%m-%d %H:%M}"


class BackupSchedule(models.Model):
    """Singleton configuration for automated database backups."""

    FREQUENCY_CHOICES = [
        ("DAILY", "Daily"),
        ("WEEKLY", "Weekly"),
    ]

    is_active = models.BooleanField("Automatic Daily Backup", default=True)
    frequency = models.CharField(max_length=10, choices=FREQUENCY_CHOICES, default="DAILY")
    run_time = models.TimeField("Backup Time", default="20:00")
    retention_count = models.PositiveIntegerField(
        "Keep Backups Count",
        default=30,
        help_text="Number of latest backups to retain. Older ones are auto-cleaned (never deletes the only valid backup).",
    )
    last_run_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Backup Schedule"
        verbose_name_plural = "Backup Schedule"

    def __str__(self):
        state = "Active" if self.is_active else "Disabled"
        return f"Backup Schedule ({self.frequency}, {state})"

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class OperationLog(models.Model):
    """Audit trail for every backup/restore related action."""

    ACTION_CHOICES = [
        ("BACKUP_STARTED", "Backup Started"),
        ("BACKUP_COMPLETED", "Backup Completed"),
        ("BACKUP_FAILED", "Backup Failed"),
        ("RESTORE_STARTED", "Restore Started"),
        ("RESTORE_COMPLETED", "Restore Completed"),
        ("RESTORE_FAILED", "Restore Failed"),
        ("BACKUP_DELETED", "Backup Deleted"),
        ("BACKUP_DOWNLOADED", "Backup Downloaded"),
        ("SCHEDULER_UPDATED", "Scheduler Settings Updated"),
    ]

    action = models.CharField(max_length=30, choices=ACTION_CHOICES)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    timestamp = models.DateTimeField(auto_now_add=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    backup_file = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(max_length=20, blank=True, default="")
    details = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-timestamp"]
        verbose_name = "Operation Log"
        verbose_name_plural = "Operation Logs"

    def __str__(self):
        return f"{self.action} @ {self.timestamp:%Y-%m-%d %H:%M}"
