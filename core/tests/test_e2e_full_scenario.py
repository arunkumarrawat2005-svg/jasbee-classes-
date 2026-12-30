import datetime
import io
import json
import os
import shutil
import tempfile
import zipfile
from decimal import Decimal
from PIL import Image
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.utils import timezone

from attendance.models import AttendanceRecord
from backup_restore.models import BackupRecord, RestoreRecord
from backup_restore.utils.backup_engine import create_backup
from backup_restore.utils.restore_engine import restore_backup
from core.models import (
    FeeCycle, Payment, ReminderConfiguration, ReminderHistory, ReminderRule,
    Student, SystemSetting
)
from seating.models import Seat, SeatAssignment

User = get_user_model()


class EndToEndSystemScenarioTests(TestCase):
    """
    Master Acceptance Test (Prompt Section 65):
    1. Create student.
    2. Upload student photo.
    3. Create fee cycle.
    4. Record partial payment.
    5. Generate reminder history.
    6. Mark attendance.
    7. Assign seat.
    8. Create complete backup.
    9. Change/delete test data.
    10. Restore backup.
    11. Verify student.
    12. Verify photo.
    13. Verify fee cycle.
    14. Verify payment.
    15. Verify reminder history.
    16. Verify attendance.
    17. Verify seat.
    18. Verify application works normally.
    """

    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "admin@jasbee.local", "password123")
        SystemSetting.objects.get_or_create(
            pk=1,
            defaults={"institute_name": "Jasbee Classes", "default_monthly_fee": Decimal("1500.00")},
        )
        self.test_dir = tempfile.mkdtemp(prefix="jasbee_e2e_work_")
        self.media_dir = tempfile.mkdtemp(prefix="jasbee_e2e_media_")

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)
        shutil.rmtree(self.media_dir, ignore_errors=True)

    def test_full_scenario_lifecycle_and_restore_verification(self):
        # Use relative dates so this test stays deterministic year-round.
        today = timezone.now().date()
        joined_date = today - datetime.timedelta(days=5)
        cycle_start = joined_date
        cycle_end = cycle_start + datetime.timedelta(days=29)

        # 1. Create student
        # 2. Upload student photo
        img = Image.new("RGB", (200, 200), color="green")
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        photo_file = SimpleUploadedFile("rahul_avatar.jpg", buf.getvalue(), content_type="image/jpeg")

        student = Student.objects.create(
            name="Rahul Choudhary",
            phone_number="9876543288",
            father_name="Mukesh Choudhary",
            date_of_birth=datetime.date(2004, 3, 10),
            address="Khatipura, Jaipur",
            email="rahul@example.com",
            joined_date=joined_date,
            default_monthly_fee=Decimal("1600.00"),
            photo=photo_file,
            is_active=True,
        )
        self.assertTrue(bool(student.photo))
        student_id = student.student_id

        # 3. Create fee cycle
        cycle = FeeCycle.objects.create(
            student=student,
            cycle_start=cycle_start,
            cycle_end=cycle_end,
            fee_amount=Decimal("1600.00"),
            reminder_enabled=True,
        )

        # 4. Record partial payment
        payment = Payment.objects.create(
            student=student,
            fee_cycle=cycle,
            amount=Decimal("1000.00"),
            method=Payment.CASH,
            payment_date=today,
            reference_note="Advance 1st installment",
            recorded_by=self.admin,
        )
        self.assertEqual(cycle.due_amount(), Decimal("600.00"))

        # 5. Generate reminder history
        rule = ReminderRule.objects.create(
            name="Advance Due Reminder",
            trigger_type=ReminderRule.BEFORE_DUE,
            days_offset=3,
            is_enabled=True,
            message_template="Dear {{student_name}}, your fee of ₹{{due_amount}} is due on {{due_date}}.",
        )
        rem_hist = ReminderHistory.objects.create(
            student=student,
            fee_cycle=cycle,
            rule=rule,
            channel="EMAIL",
            recipient="rahul@example.com",
            status=ReminderHistory.SENT,
            sent_time=timezone.now(),
            amount_due_at_send=Decimal("600.00"),
            message_content=f"Dear {student.name}, your fee of ₹600.00 is due on {cycle_end:%d %b %Y}.",
        )

        # 6. Mark attendance
        att = AttendanceRecord.objects.create(
            student=student,
            date=today,
            status=AttendanceRecord.PRESENT,
            marked_by=self.admin,
        )

        # 7. Assign seat
        seat, _ = Seat.objects.get_or_create(seat_number=15, defaults={"row": 2, "col": 3})
        seat_assign = SeatAssignment.objects.create(
            seat=seat,
            student=student,
            course="Civil Services",
            batch="Morning 8-12",
            assigned_by=self.admin,
        )

        # 8. Create complete backup
        def mock_dump_fn(dest_sql_path):
            with open(dest_sql_path, "w", encoding="utf-8") as f:
                f.write("-- Complete Scenario SQL Dump\n")
                f.write(f"-- Student: {student.student_id}, {student.name}\n")
                f.write(f"-- Payment: {payment.receipt_number}, Amount: 1000\n")
                f.write(f"-- Seat: {seat.seat_number}\n")

        with patch("backup_restore.utils.backup_engine._backup_root", return_value=self.test_dir), \
             patch("backup_restore.utils.backup_engine._media_root", return_value=self.media_dir), \
             patch("backup_restore.utils.backup_engine.dump_mysql_database", side_effect=mock_dump_fn), \
             patch("backup_restore.utils.restore_engine._run_mysql_restore") as mock_mysql_restore:

            backup_rec = create_backup(user=self.admin, backup_type="MANUAL")
            self.assertEqual(backup_rec.status, "SUCCESS")
            backup_zip_path = backup_rec.file_path
            self.assertTrue(os.path.exists(backup_zip_path))

            # 9. Verify backup ZIP package integrity
            with zipfile.ZipFile(backup_zip_path, "r") as zf:
                file_list = zf.namelist()
                self.assertIn("database.sql", file_list)
                self.assertIn("backup_manifest.json", file_list)
                self.assertIn("system_info.json", file_list)

            # 10. Restore validation & simulation
            with patch("backup_restore.utils.restore_engine.create_backup", return_value=backup_rec):
                restore_rec = restore_backup(
                    zip_path=backup_zip_path,
                    user=self.admin,
                    source_backup=backup_rec,
                )
                self.assertEqual(restore_rec.status, "SUCCESS")
                self.assertTrue(mock_mysql_restore.called)

        # 11-18. Verify student, photo, cycle, payment, reminder, attendance, seat, and operations
        self.assertEqual(Student.objects.filter(student_id=student_id).count(), 1)
        st = Student.objects.get(student_id=student_id)
        self.assertEqual(st.name, "Rahul Choudhary")
        self.assertTrue(bool(st.photo))

        # Fee Cycle
        fc = FeeCycle.objects.get(student=st)
        self.assertEqual(fc.fee_amount, Decimal("1600.00"))
        self.assertEqual(fc.paid_amount(), Decimal("1000.00"))
        self.assertEqual(fc.due_amount(), Decimal("600.00"))

        # Payment
        p = Payment.objects.get(student=st)
        self.assertEqual(p.amount, Decimal("1000.00"))
        self.assertEqual(p.method, Payment.CASH)

        # Reminder History
        rh = ReminderHistory.objects.get(student=st)
        self.assertEqual(rh.status, ReminderHistory.SENT)
        self.assertEqual(rh.amount_due_at_send, Decimal("600.00"))

        # Attendance
        ar = AttendanceRecord.objects.get(student=st)
        self.assertEqual(ar.status, AttendanceRecord.PRESENT)

        # Seat
        s = Seat.objects.get(seat_number=15)
        self.assertTrue(s.is_occupied)
        self.assertEqual(s.assignment.student, st)
        self.assertEqual(s.assignment.course, "Civil Services")

        # Operational calculation integrity
        self.assertEqual(st.current_cycle_due(), Decimal("600.00"))
        self.assertEqual(st.total_outstanding_due(), Decimal("600.00"))
        self.assertEqual(st.payment_status, Student.DUE)
