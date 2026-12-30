import datetime
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, Client
from django.urls import reverse

from core.models import (
    Student, FeeCycle, Payment, DueAdjustment, SystemSetting
)
from seating.models import Seat, SeatAssignment
from core.forms import StudentForm, FeeCycleForm

User = get_user_model()


class Final20UpgradeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser(
            username="admin", email="admin@example.com", password="password123"
        )
        self.client = Client()
        self.client.login(username="admin", password="password123")
        self.dob = datetime.date(2000, 1, 1)

    def test_r01_cascade_delete_fee_cycle_and_payments(self):
        """R01: Deleting a FeeCycle cascades to its associated payments without orphan records."""
        today = datetime.date.today()
        student = Student.objects.create(
            name="Aarav Sharma", phone_number="9876543210",
            date_of_birth=self.dob,
            joined_date=today, default_monthly_fee=Decimal("1500.00")
        )
        student.generate_cycles_up_to_today()
        cycle = student.fee_cycles.first()
        self.assertIsNotNone(cycle)

        payment = Payment.objects.create(
            student=student, fee_cycle=cycle, amount=Decimal("1000.00"),
            payment_date=today, method="CASH", recorded_by=self.user
        )
        self.assertEqual(Payment.objects.filter(student=student).count(), 1)

        # Delete fee cycle
        cycle.delete()
        self.assertEqual(FeeCycle.objects.filter(pk=cycle.pk).count(), 0)
        self.assertEqual(Payment.objects.filter(pk=payment.pk).count(), 0)

    def test_r02_automatic_rollover_and_r20_backdated_admission(self):
        """R02 & R20: Backdated joined_date creates all cycles up to today, auto rollover."""
        four_months_ago = datetime.date.today() - datetime.timedelta(days=120)
        student = Student.objects.create(
            name="Backdated Student", phone_number="9876543211",
            date_of_birth=self.dob,
            joined_date=four_months_ago, default_monthly_fee=Decimal("1500.00")
        )
        student.generate_cycles_up_to_today()
        cycles = student.fee_cycles.order_by("cycle_start")
        self.assertGreaterEqual(cycles.count(), 4)
        self.assertEqual(cycles.first().cycle_start, four_months_ago)

    def test_r04_cycle_specific_discount_and_future_rollover_reset(self):
        """R04: Temporary cycle discount applies only to that cycle; new cycles reset to standard fee."""
        today = datetime.date.today()
        student = Student.objects.create(
            name="Discount Student", phone_number="9876543212",
            date_of_birth=self.dob,
            joined_date=today - datetime.timedelta(days=35), default_monthly_fee=Decimal("2000.00")
        )
        student.generate_cycles_up_to_today()
        cycles = list(student.fee_cycles.order_by("cycle_start"))
        self.assertGreaterEqual(len(cycles), 2)

        # Apply 25% discount to first cycle
        first_cycle = cycles[0]
        first_cycle.discount_type = "PERCENTAGE"
        first_cycle.discount_value = Decimal("25.00")
        first_cycle.save()

        self.assertEqual(first_cycle.discount_amount, Decimal("500.00"))
        self.assertEqual(first_cycle.payable_amount, Decimal("1500.00"))
        self.assertEqual(first_cycle.due_amount(), Decimal("1500.00"))

        # Subsequent cycles must have discount_type NONE and standard fee
        second_cycle = cycles[1]
        self.assertEqual(second_cycle.discount_type, "NONE")
        self.assertEqual(second_cycle.discount_amount, Decimal("0.00"))
        self.assertEqual(second_cycle.payable_amount, Decimal("2000.00"))

    def test_r05_seat_propagation_and_r13_enrollment_seat_assignment(self):
        """R05 & R13: Assigning a seat at enrollment reflects across student model and profile."""
        seat, _ = Seat.objects.get_or_create(seat_number=12, defaults={"row": 1, "col": 2})
        post_data = {
            "name": "Library Student",
            "phone_number": "9876543213",
            "date_of_birth": "2000-01-01",
            "father_name": "Father",
            "address": "City",
            "assigned_seat": seat.pk,
            "course": "GATE Prep",
            "batch": "Morning",
            "default_monthly_fee": "1200.00",
            "joined_date": datetime.date.today().isoformat(),
        }
        response = self.client.post(reverse("student_create"), post_data)
        self.assertEqual(response.status_code, 302)

        student = Student.objects.get(phone_number="9876543213")
        self.assertEqual(student.current_seat_number, "Seat #12")
        self.assertTrue(SeatAssignment.objects.filter(student=student, seat=seat).exists())

    def test_r07_r08_duplicate_phone_validation_error(self):
        """R07 & R08: Duplicate phone shows friendly validation error with existing student details."""
        today = datetime.date.today()
        Student.objects.create(
            name="Existing Student", phone_number="9876543214",
            date_of_birth=self.dob,
            joined_date=today, default_monthly_fee=Decimal("1500.00")
        )

        form = StudentForm(data={
            "name": "Duplicate Student",
            "phone_number": "9876543214",
            "date_of_birth": "2000-01-01",
            "father_name": "Father",
            "address": "City",
            "default_monthly_fee": "1500.00",
            "joined_date": today.isoformat(),
        })
        self.assertFalse(form.is_valid())
        self.assertIn("phone_number", form.errors)
        self.assertTrue(any("already registered" in err for err in form.errors["phone_number"]))

    def test_r09_preserve_query_filter_on_navigation(self):
        """R09: Viewing student profile with from_query retains search and filter context."""
        today = datetime.date.today()
        student = Student.objects.create(
            name="Filter Student", phone_number="9876543215",
            date_of_birth=self.dob,
            joined_date=today, default_monthly_fee=Decimal("1500.00")
        )
        url = reverse("student_detail", kwargs={"student_id": student.student_id}) + "?from_query=q%3DFilter%26fee_status%3Ddue"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"q=Filter&amp;fee_status=due", response.content)

    def test_r17_r18_r19_dashboard_financial_breakdowns(self):
        """R17, R18, R19: Dashboard renders current cycle due, previous due, and overdue counts."""
        today = datetime.date.today()
        # Student with 2 unpaid cycles (one past overdue, one current)
        student = Student.objects.create(
            name="Overdue Student", phone_number="9876543216",
            date_of_birth=self.dob,
            joined_date=today - datetime.timedelta(days=45), default_monthly_fee=Decimal("1000.00")
        )
        student.generate_cycles_up_to_today()

        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Current Cycle Dues", response.content)
        self.assertIn(b"Previous Dues", response.content)
        self.assertIn(b"Overdue Students", response.content)

    def test_r22_system_branding_settings(self):
        """R22: Custom institute name and tagline reflect globally in context and templates."""
        setting = SystemSetting.get_solo()
        setting.institute_name = "Jasbee Academy of Excellence"
        setting.tagline = "Empowering Aspirants"
        setting.save()

        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Jasbee Academy of Excellence")
