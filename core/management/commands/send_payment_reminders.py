from django.core.management.base import BaseCommand
from core.reminders import process_all_reminders


class Command(BaseCommand):
    help = "Process and dispatch fee due reminders (alias for process_reminders)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simulate reminder processing without sending emails.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Run even if automatic reminders are disabled in settings.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        force = options["force"]

        self.stdout.write(self.style.NOTICE("Processing reminders..."))
        stats = process_all_reminders(dry_run=dry_run, force=force)

        if stats.get("status") == "disabled":
            self.stdout.write(self.style.WARNING(stats["message"]))
            return

        msg = (
            f"Done. {stats['new_cycles']} cycle(s) checked/created, "
            f"{stats['sent']} reminder(s) sent, "
            f"{stats['failed']} failed, "
            f"{stats['skipped']} skipped ({stats['no_email']} without email)."
        )
        self.stdout.write(self.style.SUCCESS(msg))
