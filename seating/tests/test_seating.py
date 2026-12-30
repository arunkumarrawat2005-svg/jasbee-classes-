import io
import openpyxl

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from core.models import Student, SystemSetting
from seating.models import Seat, SeatAssignment

User = get_user_model()


class SeatingManagementTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser("admin", "admin@jasbee.local", "password123")
        self.client.force_login(self.admin)
        SystemSetting.objects.get_or_create(
            pk=1,
            defaults={"institute_name": "Jasbee Classes"},
        )

        self.student1 = Student.objects.create(
            name="Ananya Roy",
            phone_number="9876543260",
            father_name="Subhash Roy",
            date_of_birth="2005-02-14",
            address="Shastri Nagar",
        )
        self.student2 = Student.objects.create(
            name="Karan Singh",
            phone_number="9876543261",
            father_name="Bhawani Singh",
            date_of_birth="2004-12-10",
            address="Vidhyadhar Nagar",
        )

        Seat.objects.all().delete()
        self.seat1 = Seat.objects.create(seat_number=1, row=1, col=1)
        self.seat2 = Seat.objects.create(seat_number=2, row=1, col=2)

    def test_seat_map_view(self):
        response = self.client.get(reverse("seat_map"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Visual Seat Map")

    def test_seat_assignment_and_occupancy(self):
        self.assertFalse(self.seat1.is_occupied)

        response = self.client.post(reverse("assign_seat", args=[self.seat1.pk]), {
            "student": self.student1.pk,
            "course": "UPSC Library",
            "batch": "Morning",
        })
        self.assertEqual(response.status_code, 302)

        self.seat1.refresh_from_db()
        self.assertTrue(self.seat1.is_occupied)
        self.assertEqual(self.seat1.assignment.student, self.student1)

    def test_reassignment_releases_old_seat(self):
        """Assigning a student to a new seat automatically frees their old seat."""
        SeatAssignment.objects.create(
            seat=self.seat1,
            student=self.student1,
            course="SSC",
            batch="Evening",
        )
        self.assertTrue(self.seat1.is_occupied)

        # Assign student1 to seat2
        self.client.post(reverse("assign_seat", args=[self.seat2.pk]), {
            "student": self.student1.pk,
            "course": "SSC",
            "batch": "Evening",
        })

        self.seat1.refresh_from_db()
        self.seat2.refresh_from_db()
        self.assertFalse(self.seat1.is_occupied)
        self.assertTrue(self.seat2.is_occupied)
        self.assertEqual(self.seat2.assignment.student, self.student1)

    def test_unassign_seat(self):
        SeatAssignment.objects.create(
            seat=self.seat1,
            student=self.student1,
        )
        self.assertTrue(self.seat1.is_occupied)

        response = self.client.post(reverse("unassign_seat", args=[self.seat1.pk]))
        self.assertEqual(response.status_code, 302)

        self.seat1.refresh_from_db()
        self.assertFalse(self.seat1.is_occupied)

    def test_seat_plan_export_and_import(self):
        SeatAssignment.objects.create(
            seat=self.seat1,
            student=self.student1,
            course="UPSC",
            batch="Full Day",
        )

        # Export
        export_resp = self.client.get(reverse("seat_plan_export"))
        self.assertEqual(export_resp.status_code, 200)
        self.assertIn("spreadsheetml", export_resp["Content-Type"])

        # Import new layout with existing seat1 preserved and new seat3 added
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Seat Number", "Row", "Col"])
        ws.append([1, 2, 2])  # Update seat 1 grid coordinates
        ws.append([3, 1, 3])  # New seat 3

        buf = io.BytesIO()
        wb.save(buf)
        uploaded = SimpleUploadedFile("new_seats.xlsx", buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

        import_resp = self.client.post(reverse("seat_plan_import"), {"excel_file": uploaded})
        self.assertEqual(import_resp.status_code, 302)

        # Verify seat 3 was created
        self.assertTrue(Seat.objects.filter(seat_number=3).exists())
        # Verify student assignment on seat 1 was preserved
        self.seat1.refresh_from_db()
        self.assertEqual(self.seat1.row, 2)
        self.assertEqual(self.seat1.col, 2)
        self.assertTrue(self.seat1.is_occupied)
        self.assertEqual(self.seat1.assignment.student, self.student1)
