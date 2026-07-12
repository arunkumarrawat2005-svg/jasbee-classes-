from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import ReminderLog, Student


class Command(BaseCommand):
    """
    Emails every active student who still owes money (amount_due > 0),
    as long as they haven't already been reminded within the last
    REMINDER_INTERVAL_DAYS (default 7). Run this daily via cron/Task
    Scheduler — it naturally spaces itself out using ReminderLog.

        0 9 * * * /path/to/venv/bin/python /path/to/manage.py send_payment_reminders
    """

    help = "Email active students with an outstanding balance, on a cooldown."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true",
            help="Show who would be emailed without sending anything.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        now = timezone.now()
        cooldown = timezone.timedelta(days=settings.REMINDER_INTERVAL_DAYS)

        candidates = Student.objects.filter(is_active=True)
        sent_count = 0
        skipped_count = 0

        for student in candidates:
            due = student.amount_due()
            if due <= 0:
                continue

            last_reminder = student.reminder_logs.order_by("-sent_at").first()
            if last_reminder and (now - last_reminder.sent_at) < cooldown:
                skipped_count += 1
                continue

            subject = f"[{settings.SITE_NAME}] Payment reminder — ₹{due} due"
            message = (
                f"Dear {student.name},\n\n"
                f"This is a friendly reminder that you have an outstanding balance of "
                f"₹{due} out of your total fee of ₹{student.total_fee}.\n\n"
                f"You've paid ₹{student.total_paid()} so far. Please clear the remaining "
                f"balance at your earliest convenience.\n\n"
                f"Regards,\n{settings.SITE_NAME}"
            )

            if dry_run:
                self.stdout.write(f"[dry-run] Would email {student.email} ({student.name}), due ₹{due}")
            else:
                send_mail(
                    subject, message, settings.DEFAULT_FROM_EMAIL, [student.email],
                    fail_silently=False,
                )
                ReminderLog.objects.create(student=student, amount_due_at_send=due, email_to=student.email)
                self.stdout.write(self.style.SUCCESS(f"Emailed {student.email} ({student.name}), due ₹{due}"))

            sent_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. {sent_count} reminder(s) {'would be ' if dry_run else ''}sent, "
                f"{skipped_count} skipped (reminded within the last {settings.REMINDER_INTERVAL_DAYS} days)."
            )
        )
