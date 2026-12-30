from django.core.management.base import BaseCommand
from core.reminders import process_all_reminders


class Command(BaseCommand):
    help = "Process and dispatch fee due reminders based on configurable reminder rules."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simulate reminder processing without sending emails or updating logs.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Run even if automatic reminders are disabled in settings.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        force = options["force"]

        self.stdout.write(self.style.NOTICE("Starting reminder evaluation..."))
        stats = process_all_reminders(dry_run=dry_run, force=force)

        if stats.get("status") == "disabled":
            self.stdout.write(self.style.WARNING(stats["message"]))
            return

        msg = (
            f"Reminder processing complete: "
            f"{stats['new_cycles']} cycle(s) verified/created, "
            f"{stats['sent']} email(s) sent, "
            f"{stats['failed']} failed, "
            f"{stats['skipped']} skipped ({stats['no_email']} due to missing email)."
        )
        self.stdout.write(self.style.SUCCESS(msg))
