from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from core.models import DueAdjustment, FeeCycle, Payment, ReminderRule, Student, SystemSetting

User = get_user_model()


class ReportsAndSettingsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser("admin", "admin@jasbee.local", "password123")
        self.client.force_login(self.admin)

        self.setting = SystemSetting.objects.get_or_create(
            pk=1,
            defaults={"institute_name": "Jasbee Classes", "default_monthly_fee": Decimal("1500.00")},
        )[0]

    def test_reports_hub_view(self):
        response = self.client.get(reverse("reports_hub"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Reports Center")

    def test_student_report_and_csv_export(self):
        Student.objects.create(
            name="Manish Jain",
            phone_number="9876543250",
            father_name="Sanjay Jain",
            date_of_birth="2004-03-01",
            address="C-Scheme",
        )
        response = self.client.get(reverse("report_students"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Manish Jain")

        # CSV Export
        csv_resp = self.client.get(reverse("report_students") + "?export=csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertEqual(csv_resp["Content-Type"], "text/csv")
        self.assertIn(b"Manish Jain", csv_resp.content)

    def test_balance_sheet_and_exports(self):
        student = Student.objects.create(
            name="Geeta Sharma",
            phone_number="9876543251",
            father_name="Ratan Sharma",
            date_of_birth="2005-09-09",
            address="Tonk Phatak",
        )
        Payment.objects.create(
            student=student,
            amount=Decimal("1500.00"),
            method=Payment.CASH,
        )

        response = self.client.get(reverse("balance_sheet"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "1500")

        # Excel export
        xlsx_resp = self.client.get(reverse("balance_sheet_export", args=["xlsx"]))
        self.assertEqual(xlsx_resp.status_code, 200)
        self.assertIn("spreadsheetml", xlsx_resp["Content-Type"])

        # PDF export
        pdf_resp = self.client.get(reverse("balance_sheet_export", args=["pdf"]))
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")

    def test_reminder_rule_crud(self):
        # Create rule
        create_resp = self.client.post(reverse("reminder_rule_create"), {
            "name": "5 Days Before Due",
            "trigger_type": "BEFORE_DUE",
            "days_offset": 5,
            "is_enabled": True,
            "channel": "EMAIL",
            "message_template": "Hello {{student_name}}, reminder.",
            "order": 1,
        })
        self.assertEqual(create_resp.status_code, 302)

        rule = ReminderRule.objects.get(name="5 Days Before Due")
        self.assertEqual(rule.days_offset, 5)

        # Toggle rule
        toggle_resp = self.client.post(reverse("reminder_rule_toggle", args=[rule.pk]))
        self.assertEqual(toggle_resp.status_code, 302)
        rule.refresh_from_db()
        self.assertFalse(rule.is_enabled)

        # Delete rule
        del_resp = self.client.post(reverse("reminder_rule_delete", args=[rule.pk]))
        self.assertEqual(del_resp.status_code, 302)
        self.assertFalse(ReminderRule.objects.filter(pk=rule.pk).exists())

    def test_system_settings_view_and_save(self):
        response = self.client.post(reverse("system_settings"), {
            "institute_name": "Jasbee Classes & Study Hub",
            "tagline": "Premier Library Center",
            "phone": "0141-2345678",
            "email": "info@jasbeeclasses.local",
            "address": "Main Tonk Road, Jaipur",
            "default_monthly_fee": "1800.00",
            "currency_symbol": "₹",
        })
        self.assertEqual(response.status_code, 302)

        self.setting.refresh_from_db()
        self.assertEqual(self.setting.institute_name, "Jasbee Classes & Study Hub")
        self.assertEqual(self.setting.default_monthly_fee, Decimal("1800.00"))
