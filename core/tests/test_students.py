import datetime
import io
from decimal import Decimal
from PIL import Image

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import FeeCycle, Student, SystemSetting

User = get_user_model()


class StudentModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser("admin", "admin@jasbee.local", "password123")
        SystemSetting.objects.get_or_create(
            pk=1,
            defaults={"institute_name": "Jasbee Classes", "default_monthly_fee": Decimal("1500.00")},
        )

    def test_student_id_auto_generation(self):
        """Student ID is auto-generated with format JC-YYYY-XXXX."""
        student = Student.objects.create(
            name="Rahul Sharma",
            phone_number="9876543210",
            father_name="Suresh Sharma",
            date_of_birth=datetime.date(2005, 5, 10),
            address="Civil Lines, Jaipur",
            default_monthly_fee=Decimal("1500.00"),
        )
        year = timezone.now().year
        self.assertTrue(student.student_id.startswith(f"JC-{year}-"))
        self.assertEqual(len(student.student_id), 12)

    def test_future_date_of_birth_rejected(self):
        """Date of birth in the future should raise ValidationError."""
        future_dob = timezone.now().date() + datetime.timedelta(days=10)
        student = Student(
            name="Test Future",
            phone_number="9876543210",
            father_name="Father",
            date_of_birth=future_dob,
            address="Sample Address",
        )
        with self.assertRaises(ValidationError):
            student.clean()

    def test_optional_email_handled(self):
        """Email is optional and blank email is stored as None to avoid unique index collisions."""
        student1 = Student.objects.create(
            name="Student One",
            phone_number="9876543211",
            father_name="Father One",
            date_of_birth=datetime.date(2004, 1, 1),
            address="Address 1",
            email="",
        )
        student2 = Student.objects.create(
            name="Student Two",
            phone_number="9876543212",
            father_name="Father Two",
            date_of_birth=datetime.date(2004, 2, 2),
            address="Address 2",
            email="",
        )
        self.assertIsNone(student1.email)
        self.assertIsNone(student2.email)

    def test_photo_thumbnail_generated_on_upload(self):
        """Uploading an image generates a thumbnail and saves it."""
        img = Image.new("RGB", (400, 400), color="blue")
        img_bytes = io.BytesIO()
        img.save(img_bytes, format="JPEG")
        uploaded = SimpleUploadedFile("student_photo.jpg", img_bytes.getvalue(), content_type="image/jpeg")

        student = Student.objects.create(
            name="Aarav Gupta",
            phone_number="9876543213",
            father_name="Rajesh Gupta",
            date_of_birth=datetime.date(2003, 3, 15),
            address="Moti Nagar",
            photo=uploaded,
        )
        self.assertTrue(bool(student.photo))
        self.assertTrue(bool(student.photo_thumbnail))


class StudentViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser("admin", "admin@jasbee.local", "password123")
        self.client.force_login(self.admin)
        SystemSetting.objects.get_or_create(
            pk=1,
            defaults={"institute_name": "Jasbee Classes", "default_monthly_fee": Decimal("1500.00")},
        )

        self.student = Student.objects.create(
            name="Priya Patel",
            phone_number="9876543214",
            father_name="Manoj Patel",
            date_of_birth=datetime.date(2004, 8, 20),
            address="Sector 14, Gurgaon",
            default_monthly_fee=Decimal("1600.00"),
            is_active=True,
        )

    def test_student_list_view(self):
        response = self.client.get(reverse("student_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Priya Patel")

    def test_student_detail_view(self):
        response = self.client.get(reverse("student_detail", args=[self.student.student_id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Priya Patel")
        self.assertContains(response, "Sector 14, Gurgaon")

    def test_student_create_view_creates_initial_fee_cycle(self):
        """Creating a new student automatically generates their first FeeCycle anchored by joined_date."""
        from core.models import compute_cycle_dates

        joined = timezone.now().date()
        expected_start, expected_end = compute_cycle_dates(joined, None)
        data = {
            "name": "Vikram Rathore",
            "phone_number": "9876543215",
            "father_name": "Kailash Rathore",
            "father_phone_number": "9876543216",
            "date_of_birth": "2002-11-12",
            "address": "Malviya Nagar, Jaipur",
            "email": "vikram@example.com",
            "default_monthly_fee": "1700.00",
            "joined_date": joined.isoformat(),
            "is_active": True,
        }
        response = self.client.post(reverse("student_create"), data)
        self.assertEqual(response.status_code, 302)

        created = Student.objects.get(name="Vikram Rathore")
        self.assertEqual(created.fee_cycles.count(), 1)
        cycle = created.fee_cycles.first()
        self.assertEqual(cycle.cycle_start, expected_start)
        self.assertEqual(cycle.cycle_end, expected_end)
        self.assertEqual(cycle.fee_amount, Decimal("1700.00"))

    def test_student_search_filter(self):
        Student.objects.create(
            name="Deepak Verma",
            phone_number="9876543220",
            father_name="Omprakash Verma",
            date_of_birth=datetime.date(2003, 1, 10),
            address="Delhi",
            is_active=True,
        )
        response = self.client.get(reverse("student_list") + "?q=Deepak")
        self.assertContains(response, "Deepak Verma")
        self.assertNotContains(response, "Priya Patel")
