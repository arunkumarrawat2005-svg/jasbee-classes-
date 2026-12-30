import datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import DueAdjustment, FeeCycle, Payment, Student, SystemSetting

User = get_user_model()


class FeeCycleAndPaymentTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser("admin", "admin@jasbee.local", "password123")
        self.client.force_login(self.admin)
        SystemSetting.objects.get_or_create(
            pk=1,
            defaults={"institute_name": "Jasbee Classes", "default_monthly_fee": Decimal("1500.00")},
        )

        self.student = Student.objects.create(
            name="Rahul Meena",
            phone_number="9876543230",
            father_name="Ramesh Meena",
            date_of_birth=datetime.date(2004, 6, 15),
            address="Ajmer Road",
            joined_date=datetime.date(2026, 8, 15),
            default_monthly_fee=Decimal("1500.00"),
            is_active=True,
        )

    def test_fee_cycle_admission_date_anchoring(self):
        """Cycle starts on admission date and spans exactly 1 month (15 Aug -> 14 Sep)."""
        cycle1 = FeeCycle.objects.create(
            student=self.student,
            cycle_start=datetime.date(2026, 8, 15),
            fee_amount=Decimal("1500.00"),
        )
        self.assertEqual(cycle1.cycle_end, datetime.date(2026, 9, 14))

        # Next cycle calculation
        next_start = self.student.next_cycle_start()
        self.assertEqual(next_start, datetime.date(2026, 9, 15))

    def test_custom_cycle_days(self):
        """Custom cycle days (e.g. 7 days or 90 days) calculates correct cycle_end."""
        self.student.custom_cycle_days = 90
        self.student.save()

        cycle = FeeCycle.objects.create(
            student=self.student,
            cycle_start=datetime.date(2026, 8, 15),
            fee_amount=Decimal("4500.00"),
        )
        expected_end = datetime.date(2026, 8, 15) + datetime.timedelta(days=89)
        self.assertEqual(cycle.cycle_end, expected_end)

    def test_variable_cycle_fees_and_immutability(self):
        """Changing fee on a new cycle does not alter historical cycle fee or payments."""
        cycle1 = FeeCycle.objects.create(
            student=self.student,
            cycle_start=datetime.date(2026, 8, 15),
            cycle_end=datetime.date(2026, 9, 14),
            fee_amount=Decimal("1500.00"),
        )
        # Rahul pays cycle 1 in full
        Payment.objects.create(
            student=self.student,
            fee_cycle=cycle1,
            amount=Decimal("1500.00"),
            method=Payment.CASH,
            payment_date=datetime.date(2026, 8, 16),
        )

        # Cycle 2 has an increased fee of 1700
        cycle2 = FeeCycle.objects.create(
            student=self.student,
            cycle_start=datetime.date(2026, 9, 15),
            cycle_end=datetime.date(2026, 10, 14),
            fee_amount=Decimal("1700.00"),
        )

        self.assertEqual(cycle1.paid_amount(), Decimal("1500.00"))
        self.assertEqual(cycle1.due_amount(), Decimal("0.00"))
        self.assertTrue(cycle1.is_paid)

        self.assertEqual(cycle2.paid_amount(), Decimal("0.00"))
        self.assertEqual(cycle2.due_amount(), Decimal("1700.00"))
        self.assertFalse(cycle2.is_paid)

    def test_partial_payment_and_due_calculation(self):
        """Partial payment properly reduces due balance without marking cycle as paid."""
        cycle = FeeCycle.objects.create(
            student=self.student,
            cycle_start=datetime.date(2026, 8, 15),
            cycle_end=datetime.date(2026, 9, 14),
            fee_amount=Decimal("1500.00"),
        )
        p1 = Payment.objects.create(
            student=self.student,
            fee_cycle=cycle,
            amount=Decimal("1000.00"),
            method=Payment.CASH,
        )
        self.assertEqual(cycle.paid_amount(), Decimal("1000.00"))
        self.assertEqual(cycle.due_amount(), Decimal("500.00"))
        self.assertFalse(cycle.is_paid)
        self.assertTrue(p1.receipt_number.startswith("REC-"))

        # Second partial payment clears the due
        Payment.objects.create(
            student=self.student,
            fee_cycle=cycle,
            amount=Decimal("500.00"),
            method=Payment.ONLINE,
        )
        self.assertEqual(cycle.paid_amount(), Decimal("1500.00"))
        self.assertEqual(cycle.due_amount(), Decimal("0.00"))
        self.assertTrue(cycle.is_paid)

    def test_payment_auto_allocation_oldest_due_cycle_first(self):
        """Payments without an explicitly chosen cycle auto-allocate to the oldest outstanding cycle first."""
        cycle1 = FeeCycle.objects.create(
            student=self.student,
            cycle_start=datetime.date(2026, 8, 15),
            cycle_end=datetime.date(2026, 9, 14),
            fee_amount=Decimal("1500.00"),
        )
        cycle2 = FeeCycle.objects.create(
            student=self.student,
            cycle_start=datetime.date(2026, 9, 15),
            cycle_end=datetime.date(2026, 10, 14),
            fee_amount=Decimal("1700.00"),
        )

        # Record payment of 2000 with no cycle specified
        data = {
            "amount": "2000.00",
            "method": "CASH",
            "payment_date": "2026-09-20",
            "reference_note": "Advance payment",
        }
        response = self.client.post(
            reverse("student_payment_page", args=[self.student.student_id]),
            data,
        )
        self.assertEqual(response.status_code, 302)

        # Cycle 1 should be fully paid (1500)
        self.assertEqual(cycle1.paid_amount(), Decimal("1500.00"))
        self.assertEqual(cycle1.due_amount(), Decimal("0.00"))
        self.assertTrue(cycle1.is_paid)

        # Cycle 2 should have 500 allocated (due remaining = 1200)
        self.assertEqual(cycle2.paid_amount(), Decimal("500.00"))
        self.assertEqual(cycle2.due_amount(), Decimal("1200.00"))
        self.assertFalse(cycle2.is_paid)

    def test_current_vs_previous_outstanding_due(self):
        """Dashboard properly distinguishes current cycle due from previous cycle dues."""
        cycle1 = FeeCycle.objects.create(
            student=self.student,
            cycle_start=datetime.date(2026, 8, 15),
            cycle_end=datetime.date(2026, 9, 14),
            fee_amount=Decimal("1500.00"),
        )
        Payment.objects.create(
            student=self.student,
            fee_cycle=cycle1,
            amount=Decimal("1000.00"),
        )  # 500 due on cycle 1

        cycle2 = FeeCycle.objects.create(
            student=self.student,
            cycle_start=datetime.date(2026, 9, 15),
            cycle_end=datetime.date(2026, 10, 14),
            fee_amount=Decimal("1700.00"),
        )  # 1700 due on cycle 2

        self.assertEqual(self.student.previous_outstanding_due(), Decimal("500.00"))
        self.assertEqual(self.student.current_cycle_due(), Decimal("1700.00"))
        self.assertEqual(self.student.total_outstanding_due(), Decimal("2200.00"))

    def test_due_adjustment_waiver(self):
        """Admin can waive dues with DueAdjustment without faking payments."""
        cycle = FeeCycle.objects.create(
            student=self.student,
            cycle_start=datetime.date(2026, 8, 15),
            cycle_end=datetime.date(2026, 9, 14),
            fee_amount=Decimal("1500.00"),
        )
        self.assertEqual(self.student.total_outstanding_due(), Decimal("1500.00"))

        data = {
            "amount": "1500.00",
            "reason": "Special Scholarship Waiver",
            "remarks": "Approved by Director",
        }
        response = self.client.post(
            reverse("cancel_due", args=[self.student.student_id]),
            data,
        )
        self.assertEqual(response.status_code, 302)

        self.assertEqual(self.student.total_outstanding_due(), Decimal("0.00"))
        self.assertEqual(self.student.total_paid(), Decimal("0.00"))  # Payments untouched
        self.assertEqual(self.student.total_waived(), Decimal("1500.00"))
        self.assertEqual(DueAdjustment.objects.count(), 1)

    def test_fee_cycle_soft_delete_and_restore(self):
        """Removing a fee cycle soft-deletes it; it can be restored from Removed Cycles."""
        cycle = FeeCycle.objects.create(
            student=self.student,
            cycle_start=datetime.date(2026, 8, 15),
            cycle_end=datetime.date(2026, 9, 14),
            fee_amount=Decimal("1500.00"),
        )
        # Soft delete
        response = self.client.post(reverse("fee_cycle_delete", args=[cycle.pk]))
        self.assertEqual(response.status_code, 302)

        cycle.refresh_from_db()
        self.assertTrue(cycle.is_deleted)
        self.assertIsNotNone(cycle.deleted_at)
        self.assertNotIn(cycle, self.student.fee_cycles_qs())

        # Restore
        response = self.client.post(reverse("fee_cycle_restore", args=[cycle.pk]))
        self.assertEqual(response.status_code, 302)

        cycle.refresh_from_db()
        self.assertFalse(cycle.is_deleted)
        self.assertIn(cycle, self.student.fee_cycles_qs())

    def test_payment_receipt_pdf_view(self):
        """Payment receipt PDF generation produces valid PDF bytes."""
        cycle = FeeCycle.objects.create(
            student=self.student,
            cycle_start=datetime.date(2026, 8, 15),
            fee_amount=Decimal("1500.00"),
        )
        payment = Payment.objects.create(
            student=self.student,
            fee_cycle=cycle,
            amount=Decimal("1500.00"),
            method=Payment.ONLINE,
            reference_note="UPI-123456",
        )
        response = self.client.get(reverse("payment_receipt_pdf", args=[payment.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(len(response.content) > 100)
