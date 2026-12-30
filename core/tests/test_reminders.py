import datetime
from decimal import Decimal

from django.core import mail
from django.test import TestCase
from django.utils import timezone

from core.models import (
    FeeCycle, Payment, ReminderConfiguration, ReminderHistory, ReminderRule,
    Student, SystemSetting
)
from core.reminders import process_all_reminders, render_reminder_template


class ReminderEngineTests(TestCase):
    def setUp(self):
        SystemSetting.objects.get_or_create(
            pk=1,
            defaults={"institute_name": "Jasbee Classes", "default_monthly_fee": Decimal("1500.00")},
        )
        self.config = ReminderConfiguration.objects.get_or_create(
            pk=1,
            defaults={"auto_reminders_enabled": True, "sender_name": "Jasbee Classes"},
        )[0]

        # Clear existing rules for testing
        ReminderRule.objects.all().delete()

        # Rule 1: 3 Days Before Due
        self.rule_before = ReminderRule.objects.create(
            name="3 Days Before Due",
            trigger_type=ReminderRule.BEFORE_DUE,
            days_offset=3,
            is_enabled=True,
            message_template="Hello {{student_name}}, fee of ₹{{due_amount}} is due on {{due_date}}.",
        )
        # Rule 2: On Due Date
        self.rule_on = ReminderRule.objects.create(
            name="On Due Date",
            trigger_type=ReminderRule.ON_DUE_DATE,
            days_offset=0,
            is_enabled=True,
            message_template="Hello {{student_name}}, fee of ₹{{due_amount}} is due today.",
        )

        today = timezone.now().date()
        self.student_with_email = Student.objects.create(
            name="Kavita Saini",
            phone_number="9876543240",
            father_name="Mukesh Saini",
            date_of_birth=datetime.date(2004, 4, 10),
            address="Vaishali Nagar",
            email="kavita@example.com",
            default_monthly_fee=Decimal("1500.00"),
            is_active=True,
        )

        self.student_without_email = Student.objects.create(
            name="Rohit Mehra",
            phone_number="9876543241",
            father_name="Anand Mehra",
            date_of_birth=datetime.date(2003, 7, 20),
            address="Mansarovar",
            email=None,
            default_monthly_fee=Decimal("1500.00"),
            is_active=True,
        )

    def test_template_placeholder_rendering(self):
        """Placeholders in templates are replaced with dynamic values."""
        context = {
            "student_name": "Kavita Saini",
            "due_amount": "1500.00",
            "due_date": "14 Sep 2026",
            "institute_name": "Jasbee Classes",
        }
        tpl = "Dear {{student_name}}, your fee of ₹{{due_amount}} is due on {{due_date}} at {{institute_name}}."
        rendered = render_reminder_template(tpl, context)
        self.assertIn("Kavita Saini", rendered)
        self.assertIn("1500.00", rendered)
        self.assertIn("14 Sep 2026", rendered)
        self.assertIn("Jasbee Classes", rendered)

    def test_reminder_dispatched_and_logged(self):
        """Active student with due fee and email receives reminder and history is logged."""
        today = timezone.now().date()
        due_date = today + datetime.timedelta(days=3)  # Matches rule_before

        cycle = FeeCycle.objects.create(
            student=self.student_with_email,
            cycle_start=today - datetime.timedelta(days=27),
            cycle_end=due_date,
            fee_amount=Decimal("1500.00"),
            reminder_enabled=True,
        )

        mail.outbox = []
        stats = process_all_reminders(dry_run=False, force=True)

        self.assertEqual(stats["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["kavita@example.com"])

        # History log check
        history = ReminderHistory.objects.filter(student=self.student_with_email).first()
        self.assertIsNotNone(history)
        self.assertEqual(history.status, ReminderHistory.SENT)
        self.assertEqual(history.amount_due_at_send, Decimal("1500.00"))

    def test_missing_email_is_gracefully_skipped(self):
        """Student without email is logged as SKIPPED without failing or crashing."""
        today = timezone.now().date()
        due_date = today + datetime.timedelta(days=3)

        cycle = FeeCycle.objects.create(
            student=self.student_without_email,
            cycle_start=today - datetime.timedelta(days=27),
            cycle_end=due_date,
            fee_amount=Decimal("1500.00"),
            reminder_enabled=True,
        )

        mail.outbox = []
        stats = process_all_reminders(dry_run=False, force=True)

        self.assertEqual(stats["skipped"], 1)
        self.assertEqual(stats["no_email"], 1)
        self.assertEqual(len(mail.outbox), 0)

        history = ReminderHistory.objects.filter(student=self.student_without_email).first()
        self.assertIsNotNone(history)
        self.assertEqual(history.status, ReminderHistory.SKIPPED)
        self.assertIn("No email address", history.error_message)

    def test_stop_condition_zero_due_stops_reminders(self):
        """If a fee cycle due amount is zero, NO reminders are dispatched."""
        today = timezone.now().date()
        due_date = today + datetime.timedelta(days=3)

        cycle = FeeCycle.objects.create(
            student=self.student_with_email,
            cycle_start=today - datetime.timedelta(days=27),
            cycle_end=due_date,
            fee_amount=Decimal("1500.00"),
            reminder_enabled=True,
        )
        # Fully paid
        Payment.objects.create(
            student=self.student_with_email,
            fee_cycle=cycle,
            amount=Decimal("1500.00"),
        )

        mail.outbox = []
        stats = process_all_reminders(dry_run=False, force=True)

        self.assertEqual(stats["sent"], 0)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(ReminderHistory.objects.count(), 0)

    def test_duplicate_reminder_prevention(self):
        """System never sends the same reminder rule twice for the same cycle."""
        today = timezone.now().date()
        due_date = today + datetime.timedelta(days=3)

        cycle = FeeCycle.objects.create(
            student=self.student_with_email,
            cycle_start=today - datetime.timedelta(days=27),
            cycle_end=due_date,
            fee_amount=Decimal("1500.00"),
            reminder_enabled=True,
        )

        mail.outbox = []
        stats1 = process_all_reminders(dry_run=False, force=True)
        self.assertEqual(stats1["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)

        # Run second time
        stats2 = process_all_reminders(dry_run=False, force=True)
        self.assertEqual(stats2["sent"], 0)
        self.assertEqual(len(mail.outbox), 1)  # Still 1 total email sent
