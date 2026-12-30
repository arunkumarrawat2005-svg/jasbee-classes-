import datetime

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from attendance.models import AttendanceRecord
from core.models import Student, SystemSetting

User = get_user_model()


class AttendanceTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser("admin", "admin@jasbee.local", "password123")
        self.client.force_login(self.admin)
        SystemSetting.objects.get_or_create(
            pk=1,
            defaults={"institute_name": "Jasbee Classes"},
        )

        self.student1 = Student.objects.create(
            name="Siddharth Malhotra",
            phone_number="9876543270",
            father_name="Sunil Malhotra",
            date_of_birth="2003-05-12",
            address="Bapu Nagar",
            is_active=True,
        )
        self.student2 = Student.objects.create(
            name="Divya Sharma",
            phone_number="9876543271",
            father_name="Madan Sharma",
            date_of_birth="2004-09-18",
            address="Jawahar Nagar",
            is_active=True,
        )

    def test_attendance_dashboard_view(self):
        response = self.client.get(reverse("attendance:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Attendance")

    def test_mark_daily_attendance(self):
        today = timezone.now().date()
        post_data = {
            "date": today.isoformat(),
            f"status_{self.student1.pk}": AttendanceRecord.PRESENT,
            f"status_{self.student2.pk}": AttendanceRecord.ABSENT,
        }
        response = self.client.post(reverse("attendance:mark"), post_data)
        self.assertEqual(response.status_code, 302)

        rec1 = AttendanceRecord.objects.get(student=self.student1, date=today)
        rec2 = AttendanceRecord.objects.get(student=self.student2, date=today)
        self.assertEqual(rec1.status, AttendanceRecord.PRESENT)
        self.assertEqual(rec2.status, AttendanceRecord.ABSENT)

    def test_bulk_mark_attendance(self):
        today = timezone.now().date()
        post_data = {
            "date": today.isoformat(),
            "bulk_action": "all_present",
        }
        response = self.client.post(reverse("attendance:mark"), post_data)
        self.assertEqual(response.status_code, 302)

        self.assertEqual(AttendanceRecord.objects.filter(date=today, status=AttendanceRecord.PRESENT).count(), 2)

    def test_monthly_report_percentage_calculation(self):
        # Create 10 days of records: student1 present 8 days, absent 2 days (80%)
        base_date = timezone.now().date().replace(day=1)
        for i in range(10):
            d = base_date + datetime.timedelta(days=i)
            AttendanceRecord.objects.create(
                student=self.student1,
                date=d,
                status=AttendanceRecord.PRESENT if i < 8 else AttendanceRecord.ABSENT,
            )

        response = self.client.get(reverse("attendance:monthly_report"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Siddharth Malhotra")
        self.assertContains(response, "80.0%")

    def test_attendance_exports(self):
        today = timezone.now().date()
        AttendanceRecord.objects.create(
            student=self.student1,
            date=today,
            status=AttendanceRecord.PRESENT,
        )

        # CSV
        csv_resp = self.client.get(reverse("attendance:export_list", args=["csv"]))
        self.assertEqual(csv_resp.status_code, 200)
        self.assertEqual(csv_resp["Content-Type"], "text/csv")

        # Excel
        xlsx_resp = self.client.get(reverse("attendance:export_list", args=["excel"]))
        self.assertEqual(xlsx_resp.status_code, 200)
        self.assertIn("spreadsheetml", xlsx_resp["Content-Type"])

        # PDF
        pdf_resp = self.client.get(reverse("attendance:export_list", args=["pdf"]))
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")
