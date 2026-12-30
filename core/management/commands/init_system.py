import getpass
import os
import sys

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from core.models import ReminderConfiguration, SystemSetting
from seating.models import Seat

User = get_user_model()


class Command(BaseCommand):
    help = (
        "Initializes database migrations, seating layout, system settings, and "
        "(only when explicitly authorized) an administrator account."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--admin-username",
            default=os.environ.get("JASBEE_INIT_ADMIN_USERNAME", ""),
            help="Username for initial superuser (or set JASBEE_INIT_ADMIN_USERNAME).",
        )
        parser.add_argument(
            "--admin-email",
            default=os.environ.get("JASBEE_INIT_ADMIN_EMAIL", ""),
            help="Email for initial superuser (or set JASBEE_INIT_ADMIN_EMAIL).",
        )
        parser.add_argument(
            "--no-admin-prompt",
            action="store_true",
            help="Do not interactively prompt for superuser creation.",
        )

    def _provision_admin(self, options):
        if User.objects.filter(is_superuser=True).exists():
            self.stdout.write("Admin account already exists.")
            return

        username = (options.get("admin_username") or "").strip()
        email = (options.get("admin_email") or "").strip()
        password = os.environ.get("JASBEE_INIT_ADMIN_PASSWORD", "")

        if username and password:
            # Explicit env/CLI provisioning (never hardcoded defaults).
            try:
                candidate = User(username=username, email=email)
                validate_password(password, user=candidate)
            except ValidationError as exc:
                raise CommandError(
                    "Initial admin password does not meet security policy: "
                    + " ".join(exc.messages)
                )
            User.objects.create_superuser(username=username, email=email, password=password)
            self.stdout.write(self.style.SUCCESS(f"Created superuser account '{username}'."))
            return

        # Interactive prompt allowed only in interactive terminals (not CI/prod scripts).
        if not options.get("no_admin_prompt") and sys.stdin.isatty() and settings.DEBUG:
            self.stdout.write(self.style.NOTICE("No superuser exists yet. Create one now:"))
            username = username or input("Admin username: ").strip()
            if not username:
                self.stdout.write(self.style.WARNING("Skipped admin creation (empty username)."))
                return
            email = email or input("Admin email (optional): ").strip()
            pw1 = getpass.getpass("Admin password (min 10 chars): ")
            pw2 = getpass.getpass("Confirm admin password: ")
            if pw1 != pw2:
                raise CommandError("Passwords do not match.")
            try:
                validate_password(pw1, user=User(username=username, email=email))
            except ValidationError as exc:
                raise CommandError(
                    "Password does not meet security policy: " + " ".join(exc.messages)
                )
            User.objects.create_superuser(username=username, email=email, password=pw1)
            self.stdout.write(self.style.SUCCESS(f"Created superuser account '{username}'."))
            return

        self.stdout.write(
            self.style.WARNING(
                "No superuser exists. Automatic default account creation is disabled for security. "
                "Run `python manage.py createsuperuser` to create an administrator account."
            )
        )

    def handle(self, *args, **options):
        self.stdout.write("1. Running database migrations...")
        call_command("migrate", interactive=False)

        self.stdout.write("2. Checking administrator account...")
        self._provision_admin(options)

        self.stdout.write("3. Initializing seating layout...")
        if Seat.objects.count() == 0:
            seats_to_create = []
            for num in range(1, 61):
                row = ((num - 1) // 10) + 1
                col = ((num - 1) % 10) + 1
                seats_to_create.append(Seat(seat_number=num, row=row, col=col))
            Seat.objects.bulk_create(seats_to_create)
            self.stdout.write(self.style.SUCCESS("Initialized 60 seats layout."))

        self.stdout.write("4. Initializing system configuration...")
        SystemSetting.get_solo()
        ReminderConfiguration.get_solo()

        self.stdout.write(self.style.SUCCESS("[SUCCESS] Jasbee Classes database initialized successfully!"))
