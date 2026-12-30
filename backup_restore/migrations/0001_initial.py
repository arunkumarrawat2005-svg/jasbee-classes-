import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="BackupSchedule",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("is_active", models.BooleanField(default=False)),
                ("frequency", models.CharField(
                    choices=[("DAILY", "Daily"), ("WEEKLY", "Weekly"), ("MONTHLY", "Monthly"),
                             ("CUSTOM", "Custom (cron expression)")],
                    default="DAILY", max_length=10,
                )),
                ("run_time", models.TimeField(default="02:00")),
                ("custom_cron", models.CharField(
                    blank=True, default="", max_length=100,
                    help_text="Only used when frequency = Custom, e.g. '0 2 * * *'",
                )),
                ("retention_count", models.PositiveIntegerField(
                    default=10, help_text="How many backups to keep. Older ones are auto-deleted.",
                )),
                ("last_run_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "verbose_name": "Backup Schedule",
                "verbose_name_plural": "Backup Schedule",
            },
        ),
        migrations.CreateModel(
            name="BackupRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("filename", models.CharField(max_length=255)),
                ("file_path", models.CharField(max_length=1000)),
                ("size_bytes", models.BigIntegerField(default=0)),
                ("backup_type", models.CharField(
                    choices=[("MANUAL", "Manual"), ("SCHEDULED", "Scheduled"), ("UPLOADED", "Uploaded")],
                    default="MANUAL", max_length=20,
                )),
                ("status", models.CharField(
                    choices=[("IN_PROGRESS", "In Progress"), ("SUCCESS", "Success"), ("FAILED", "Failed")],
                    default="IN_PROGRESS", max_length=20,
                )),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("error_message", models.TextField(blank=True, default="")),
                ("created_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="OperationLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(
                    choices=[
                        ("BACKUP_STARTED", "Backup Started"), ("BACKUP_COMPLETED", "Backup Completed"),
                        ("BACKUP_FAILED", "Backup Failed"), ("RESTORE_STARTED", "Restore Started"),
                        ("RESTORE_COMPLETED", "Restore Completed"), ("RESTORE_FAILED", "Restore Failed"),
                        ("BACKUP_DELETED", "Backup Deleted"), ("BACKUP_DOWNLOADED", "Backup Downloaded"),
                        ("SCHEDULER_UPDATED", "Scheduler Settings Updated"),
                    ],
                    max_length=30,
                )),
                ("timestamp", models.DateTimeField(auto_now_add=True)),
                ("ip_address", models.GenericIPAddressField(blank=True, null=True)),
                ("backup_file", models.CharField(blank=True, default="", max_length=255)),
                ("status", models.CharField(blank=True, default="", max_length=20)),
                ("details", models.TextField(blank=True, default="")),
                ("user", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                "ordering": ["-timestamp"],
            },
        ),
        migrations.CreateModel(
            name="RestoreRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("uploaded_filename", models.CharField(blank=True, default="", max_length=255)),
                ("restored_at", models.DateTimeField(auto_now_add=True)),
                ("status", models.CharField(
                    choices=[("IN_PROGRESS", "In Progress"), ("SUCCESS", "Success"), ("FAILED", "Failed")],
                    default="IN_PROGRESS", max_length=20,
                )),
                ("notes", models.TextField(blank=True, default="")),
                ("restored_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                    to=settings.AUTH_USER_MODEL,
                )),
                ("source_backup", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                    to="backup_restore.backuprecord",
                )),
            ],
            options={
                "ordering": ["-restored_at"],
            },
        ),
    ]
