"""
Runs the automatic backup if one is due, based on BackupSchedule.

This command is deliberately simple and idempotent - it is meant to be
triggered periodically (e.g. every 15-60 minutes) by:
  - Linux/Docker: a cron entry
  - Windows: Task Scheduler running
        docker compose exec -T web python manage.py run_scheduled_backups
  every hour.

It figures out on its own whether a backup is actually due, so it is
safe to call it more often than the configured frequency.
"""
import datetime

from django.core.management.base import BaseCommand

from backup_restore.models import BackupSchedule
from backup_restore.utils.backup_engine import create_backup


class Command(BaseCommand):
    help = "Runs the scheduled backup if one is due according to BackupSchedule settings."

    def handle(self, *args, **options):
        schedule = BackupSchedule.get_solo()

        if not schedule.is_active:
            self.stdout.write("Scheduler is not active. Nothing to do.")
            return

        now = datetime.datetime.now()

        if not self._is_due(schedule, now):
            self.stdout.write("No backup due right now.")
            return

        self.stdout.write("Backup is due - starting...")
        try:
            record = create_backup(user=None, backup_type="SCHEDULED")
            schedule.last_run_at = now
            schedule.save(update_fields=["last_run_at"])
            self.stdout.write(self.style.SUCCESS(f"Scheduled backup completed: {record.filename}"))
        except Exception as exc:  # noqa: BLE001
            self.stdout.write(self.style.ERROR(f"Scheduled backup failed: {exc}"))

    def _is_due(self, schedule, now):
        last = schedule.last_run_at
        if last is None:
            return True

        elapsed = now - last

        if schedule.frequency == "DAILY":
            return elapsed >= datetime.timedelta(days=1)
        if schedule.frequency == "WEEKLY":
            return elapsed >= datetime.timedelta(weeks=1)
        if schedule.frequency == "MONTHLY":
            return elapsed >= datetime.timedelta(days=30)
        if schedule.frequency == "CUSTOM":
            # Custom cron expressions need a real scheduler (e.g. django-crontab
            # or Celery beat) to evaluate properly. Falls back to daily here.
            return elapsed >= datetime.timedelta(days=1)
        return False
