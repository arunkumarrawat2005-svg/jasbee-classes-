"""
Security regression tests covering all P0–P3 remediated vulnerabilities.
"""

import datetime
import io
import logging
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
from PIL import Image

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.utils import get_random_secret_key
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from attendance.utils import exports as att_exports
from backup_restore.models import BackupRecord
from backup_restore.utils.backup_engine import create_backup, is_encrypted_backup
from backup_restore.utils.restore_engine import RestoreValidationError, validate_archive_paths, validate_backup
from backup_restore.views import _validate_custom_destination
from core.logging_filters import SensitiveDataFilter
from core.models import FeeCycle, Payment, Student, SystemSetting
from core.reports import payments_to_excel, render_receipt_pdf
from core.security_utils import (
    get_client_ip,
    is_path_within,
    redact_sensitive_text,
    safe_attachment_filename,
    safe_xml_text,
    sanitize_spreadsheet_cell,
    validate_image_file,
)
from seating.models import Seat, SeatAssignment

User = get_user_model()


class AuthenticationAndSessionSecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="staffuser",
            email="staff@example.com",
            password="VeryStrongPassword!99",
            is_staff=True,
            is_superuser=False,
        )

    def tearDown(self):
        cache.clear()

    def test_single_throttled_auth_backend_no_fallback(self):
        """V-01: Unthrottled ModelBackend must NOT be present as a fallback."""
        self.assertEqual(settings.AUTHENTICATION_BACKENDS, ["core.backends.ThrottledModelBackend"])

    @override_settings(LOGIN_MAX_ATTEMPTS=3, LOGIN_IP_MAX_ATTEMPTS=10, LOGIN_LOCKOUT_MINUTES=15)
    def test_lockout_blocks_even_valid_password(self):
        """V-01: After max failed attempts, even the RIGHT password is blocked (no bypass)."""
        client = Client()
        for _ in range(3):
            resp = client.post(reverse("login"), {"username": "staffuser", "password": "wrong-password"})
            self.assertEqual(resp.status_code, 200)

        # Now try the VALID password from the same IP — MUST still be denied!
        resp = client.post(reverse("login"), {"username": "staffuser", "password": "VeryStrongPassword!99"})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.wsgi_request.user.is_authenticated)

    @override_settings(LOGIN_MAX_ATTEMPTS=3, LOGIN_IP_MAX_ATTEMPTS=10, LOGIN_LOCKOUT_MINUTES=15)
    def test_successful_login_resets_user_ip_counter_and_rotates_session(self):
        """P0.5 & V-01: Successful login clears attempts and rotates session key."""
        client = Client()
        client.get(reverse("login"))
        old_session = client.session.session_key
        # 2 failed attempts (below threshold of 3)
        client.post(reverse("login"), {"username": "staffuser", "password": "bad"})
        client.post(reverse("login"), {"username": "staffuser", "password": "bad"})

        # Valid login succeeds
        resp = client.post(reverse("login"), {"username": "staffuser", "password": "VeryStrongPassword!99"})
        self.assertEqual(resp.status_code, 302)
        self.assertNotEqual(client.session.session_key, old_session)

        # Logout invalidates session
        client.post(reverse("logout"))
        dash = client.get(reverse("dashboard"))
        self.assertEqual(dash.status_code, 302)

    def test_session_and_csrf_cookie_flags(self):
        """P0.5: Cookie security attributes are hardened."""
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertTrue(settings.CSRF_COOKIE_HTTPONLY)
        self.assertTrue(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE)
        self.assertEqual(settings.SESSION_COOKIE_SAMESITE, "Lax")
        self.assertEqual(settings.CSRF_COOKIE_SAMESITE, "Lax")

    def test_trusted_proxy_ip_handling(self):
        """V-14: X-Forwarded-For is ignored unless REMOTE_ADDR is in TRUSTED_PROXY_IPS."""
        class DummyReq:
            def __init__(self, remote, xff=""):
                self.META = {"REMOTE_ADDR": remote, "HTTP_X_FORWARDED_FOR": xff}

        with override_settings(TRUSTED_PROXY_IPS=["10.0.0.1"]):
            self.assertEqual(get_client_ip(DummyReq("203.0.113.5", "1.2.3.4")), "203.0.113.5")
            self.assertEqual(get_client_ip(DummyReq("10.0.0.1", "198.51.100.7, 10.0.0.1")), "198.51.100.7")

    def test_init_system_never_creates_default_admin_password(self):
        """P0.4 / S-03: init_system refuses to create default password123 admin."""
        User.objects.all().delete()
        out = io.StringIO()
        call_command("init_system", "--no-admin-prompt", stdout=out)
        self.assertEqual(User.objects.filter(is_superuser=True).count(), 0)
        self.assertNotIn("password123", out.getvalue().lower())


class AuthorizationAndCSRFTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            username="regular_staff",
            email="r@example.com",
            password="StaffPassword!1234",
            is_staff=True,
            is_superuser=False,
        )
        self.superuser = User.objects.create_superuser(
            username="super_admin",
            email="super@example.com",
            password="SuperPassword!1234",
        )
        self.regular_user = User.objects.create_user(
            username="plain_user",
            email="p@example.com",
            password="PlainPassword!1234",
            is_staff=False,
            is_superuser=False,
        )
        self.student = Student.objects.create(
            name="Test Student",
            phone_number="9876500001",
            father_name="Father",
            date_of_birth=datetime.date(2004, 1, 1),
            address="City",
            default_monthly_fee=Decimal("1000.00"),
        )
        self.cycle = FeeCycle.objects.create(
            student=self.student,
            cycle_start=datetime.date(2026, 12, 1),
            fee_amount=Decimal("1000.00"),
        )
        self.seat = Seat.objects.create(seat_number=99, row=1, col=1)
        SeatAssignment.objects.create(seat=self.seat, student=self.student)

    def test_non_superuser_staff_blocked_from_backup_restore(self):
        """V-03: Ordinary staff MUST get 403 on all backup/restore endpoints."""
        client = Client()
        client.force_login(self.staff)
        for url in [
            reverse("backup_restore:dashboard"),
            reverse("backup_restore:history"),
            reverse("backup_restore:upload"),
            reverse("backup_restore:scheduler"),
        ]:
            resp = client.get(url)
            self.assertEqual(resp.status_code, 403, f"Expected 403 on {url}")
        self.assertEqual(client.post(reverse("backup_restore:create")).status_code, 403)

    def test_non_superuser_staff_blocked_from_system_settings_and_purge(self):
        """V-03: Ordinary staff cannot change system settings or purge fee cycles."""
        client = Client()
        client.force_login(self.staff)
        self.assertEqual(client.get(reverse("system_settings")).status_code, 403)
        self.assertEqual(client.get(reverse("reminder_settings")).status_code, 403)
        self.assertEqual(client.post(reverse("fee_cycle_purge", args=[self.cycle.pk])).status_code, 403)

    def test_cancel_due_requires_explicit_permission(self):
        """V-03: cancel_due enforces core.cancel_due permission."""
        client = Client()
        client.force_login(self.staff)
        resp = client.post(
            reverse("cancel_due", args=[self.student.student_id]),
            {"amount": "1000.00", "reason": "Unauthorized waiver"},
        )
        self.assertEqual(resp.status_code, 403)

    def test_state_changing_endpoints_reject_get_requests(self):
        """V-05: Destructive/state-changing views return 405 on HTTP GET."""
        client = Client()
        client.force_login(self.superuser)

        self.assertEqual(client.get(reverse("fee_cycle_delete", args=[self.cycle.pk])).status_code, 405)
        self.cycle.refresh_from_db()
        self.assertFalse(self.cycle.is_deleted)

        self.assertEqual(client.get(reverse("unassign_seat", args=[self.seat.pk])).status_code, 405)
        self.seat.refresh_from_db()
        self.assertTrue(self.seat.is_occupied)

        self.assertEqual(client.get(reverse("send_reminders_now")).status_code, 405)
        self.assertEqual(client.get(reverse("send_report_now")).status_code, 405)

    def test_csrf_enforcement_active_on_post(self):
        """P2.3: POST without CSRF token is rejected when enforce_csrf_checks=True."""
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.superuser)
        resp = csrf_client.post(reverse("unassign_seat", args=[self.seat.pk]))
        self.assertEqual(resp.status_code, 403)
        self.seat.refresh_from_db()
        self.assertTrue(self.seat.is_occupied)


class BackupAndArchiveSecurityTests(TestCase):
    def setUp(self):
        self.superuser = User.objects.create_superuser("boss", "boss@example.com", "BossStrongPass!99")
        self.test_dir = tempfile.mkdtemp(prefix="jasbee_sec_bk_")
        self.client = Client()
        self.client.force_login(self.superuser)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_custom_destination_rejected_when_allowlist_empty_or_outside(self):
        """V-04: Arbitrary OS directory writes via custom_destination are blocked."""
        with override_settings(BACKUP_ALLOWED_DIRS=[]):
            dest, err = _validate_custom_destination(self.test_dir)
            self.assertIsNone(dest)
            self.assertIsNotNone(err)

        allowed = os.path.join(self.test_dir, "approved")
        os.makedirs(allowed, exist_ok=True)
        outside = os.path.join(self.test_dir, "outside")
        with override_settings(BACKUP_ALLOWED_DIRS=[allowed]):
            self.assertIsNone(_validate_custom_destination(outside)[0])
            self.assertIsNone(_validate_custom_destination(os.path.join(allowed, "..", "outside"))[0])
            ok_dest, ok_err = _validate_custom_destination(os.path.join(allowed, "sub"))
            self.assertIsNone(ok_err)
            self.assertIsNotNone(ok_dest)

    def test_upload_backup_filename_traversal_cannot_escape_tmp_dir(self):
        """V-04: Uploaded filename with '../' is never used directly on disk."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("database.sql", "CREATE TABLE t (id INT);")
        evil_upload = SimpleUploadedFile(
            "../../escape_attempt.zip",
            buf.getvalue(),
            content_type="application/zip",
        )
        with patch("backup_restore.views._backup_root", return_value=self.test_dir), \
             patch("backup_restore.utils.backup_engine._backup_root", return_value=self.test_dir):
            resp = self.client.post(reverse("backup_restore:upload"), {"backup_file": evil_upload})
            self.assertEqual(resp.status_code, 200)
            saved_path = self.client.session["pending_restore_path"]
            tmp_dir = os.path.join(self.test_dir, "_uploads_tmp")
            self.assertTrue(is_path_within(saved_path, tmp_dir))
            self.assertNotIn("escape_attempt", os.path.basename(saved_path))

    def test_download_backup_blocks_record_outside_backup_root(self):
        """V-04: Tampered BackupRecord.file_path outside BACKUP_ROOT returns 404."""
        outside_file = os.path.join(tempfile.gettempdir(), "jasbee_outside_dummy.zip")
        with open(outside_file, "wb") as f:
            f.write(b"secret")
        try:
            rec = BackupRecord.objects.create(
                filename="tampered.zip",
                file_path=outside_file,
                status="SUCCESS",
            )
            with patch("backup_restore.views._backup_root", return_value=self.test_dir):
                resp = self.client.get(reverse("backup_restore:download", args=[rec.pk]))
                self.assertEqual(resp.status_code, 404)
        finally:
            if os.path.exists(outside_file):
                os.remove(outside_file)

    def test_archive_rejects_symlinks_and_zip_bomb(self):
        """V-02: validate_archive_paths rejects symlinks; validate_backup rejects excessive ratio."""
        sym_zip = os.path.join(self.test_dir, "sym.zip")
        with zipfile.ZipFile(sym_zip, "w") as zf:
            zi = zipfile.ZipInfo("link_to_etc")
            zi.create_system = 3  # Unix
            zi.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(zi, "/etc/passwd")
        with zipfile.ZipFile(sym_zip, "r") as zf:
            with self.assertRaises(RestoreValidationError):
                validate_archive_paths(zf, self.test_dir)

        bomb_zip = os.path.join(self.test_dir, "bomb.zip")
        with zipfile.ZipFile(bomb_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            # 1 MB of zeros compresses to ~1 KB (ratio > 100)
            zf.writestr("database.sql", "0" * (1024 * 1024))
        with self.assertRaises(RestoreValidationError):
            validate_backup(bomb_zip)

    def test_encrypted_backup_roundtrip_validation(self):
        """P0.3: Backups encrypted with BACKUP_ENCRYPTION_KEY are unreadable without key & valid with it."""
        key = Fernet.generate_key().decode()
        with override_settings(BACKUP_ENCRYPTION_KEY=key), \
             patch("backup_restore.utils.backup_engine._backup_root", return_value=self.test_dir), \
             patch("backup_restore.utils.backup_engine.dump_mysql_database", side_effect=lambda p: open(p, "w").write("CREATE TABLE a (id INT);")):
            rec = create_backup(user=self.superuser, backup_type="MANUAL")
            self.assertTrue(rec.filename.endswith(".zip.enc"))
            self.assertTrue(is_encrypted_backup(rec.file_path))
            self.assertFalse(zipfile.is_zipfile(rec.file_path))

            info = validate_backup(rec.file_path)
            self.assertTrue(info["encrypted"])
            self.assertTrue(info["is_valid"])

        # Without key, validation fails safely
        with override_settings(BACKUP_ENCRYPTION_KEY=""):
            with self.assertRaises(RestoreValidationError):
                validate_backup(rec.file_path)


class MediaUploadAndExportSecurityTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.mkdtemp(prefix="jasbee_sec_media_")
        self.staff = User.objects.create_user(
            username="media_staff", email="m@example.com", password="StaffPassword!1234", is_staff=True
        )
        self.plain = User.objects.create_user(
            username="media_plain", email="mp@example.com", password="PlainPassword!1234", is_staff=False
        )
        os.makedirs(os.path.join(self.media_dir, "student_photos"), exist_ok=True)
        img_path = os.path.join(self.media_dir, "student_photos", "sample.jpg")
        Image.new("RGB", (32, 32), color="red").save(img_path, format="JPEG")

    def tearDown(self):
        shutil.rmtree(self.media_dir, ignore_errors=True)

    def test_student_photo_requires_authenticated_staff(self):
        """P1.5: /media/student_photos/... is NOT publicly accessible."""
        with override_settings(MEDIA_ROOT=self.media_dir):
            anon = Client()
            self.assertEqual(anon.get("/media/student_photos/sample.jpg").status_code, 302)

            plain_client = Client()
            plain_client.force_login(self.plain)
            self.assertEqual(plain_client.get("/media/student_photos/sample.jpg").status_code, 403)

            staff_client = Client()
            staff_client.force_login(self.staff)
            ok = staff_client.get("/media/student_photos/sample.jpg")
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(ok["X-Content-Type-Options"], "nosniff")
            self.assertIn("private", ok["Cache-Control"])
            ok.close()

            # Traversal blocked
            self.assertEqual(staff_client.get("/media/student_photos/../../manage.py").status_code, 404)

    def test_logo_upload_rejects_svg_and_fake_image(self):
        """V-09: SystemSetting.logo rejects SVG and disguised non-image files."""
        svg = SimpleUploadedFile("evil.svg", b"<svg onload='alert(1)'></svg>", content_type="image/svg+xml")
        with self.assertRaises(ValidationError):
            validate_image_file(svg)

        fake_jpg = SimpleUploadedFile("shell.jpg", b"<?php echo 1; ?>", content_type="image/jpeg")
        with self.assertRaises(ValidationError):
            validate_image_file(fake_jpg)

        # Real PNG passes
        buf = io.BytesIO()
        Image.new("RGB", (100, 100), color="green").save(buf, format="PNG")
        good_png = SimpleUploadedFile("logo.png", buf.getvalue(), content_type="image/png")
        validate_image_file(good_png)

    def test_csv_formula_and_reportlab_xml_sanitization(self):
        """V-07 & V-08: Spreadsheet formula triggers neutralized and XML escaped."""
        self.assertEqual(sanitize_spreadsheet_cell("=CMD|' /C calc'!A0"), "'=CMD|' /C calc'!A0")
        self.assertEqual(sanitize_spreadsheet_cell("+1+1"), "'+1+1")
        self.assertEqual(sanitize_spreadsheet_cell("@SUM(A1:A2)"), "'@SUM(A1:A2)")
        self.assertEqual(sanitize_spreadsheet_cell(Decimal("1500.00")), Decimal("1500.00"))
        self.assertEqual(safe_xml_text('<img src="/etc/passwd">'), "&lt;img src=&quot;/etc/passwd&quot;&gt;")
        self.assertNotIn("/", safe_attachment_filename("../../evil\r\n.pdf"))

    def test_receipt_pdf_handles_markup_in_student_name(self):
        """V-07: ReportLab PDF generation safely escapes angle brackets/tags."""
        student = Student.objects.create(
            name="<b>Bad</b> Name",
            phone_number="9876500009",
            father_name="Father",
            date_of_birth=datetime.date(2004, 1, 1),
            address="Addr",
            default_monthly_fee=Decimal("500.00"),
        )
        payment = Payment.objects.create(student=student, amount=Decimal("500.00"), method=Payment.CASH)
        pdf_bytes = render_receipt_pdf(payment)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))


class LoggingAndStartupConfigTests(TestCase):
    def test_sensitive_data_filter_redacts_secrets_and_emails(self):
        """P2.6: SensitiveDataFilter masks passwords, tokens, and email addresses."""
        filt = SensitiveDataFilter()
        rec = logging.LogRecord(
            name="core",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="DB_PASSWORD=SuperSecretValue99 api_key=abc123 user=alice@example.org",
            args=(),
            exc_info=None,
        )
        filt.filter(rec)
        msg = rec.getMessage()
        self.assertNotIn("SuperSecretValue99", msg)
        self.assertNotIn("abc123", msg)
        self.assertNotIn("alice@example.org", msg)
        self.assertIn("[REDACTED]", msg)

    def test_production_startup_rejects_missing_or_placeholder_secret_key(self):
        """P0.1 & P1.4: DEBUG=False fails fast on weak/placeholder SECRET_KEY."""
        env = os.environ.copy()
        env.pop("DJANGO_TEST", None)
        env["DEBUG"] = "False"
        env["DJANGO_SECRET_KEY"] = "change-this-to-a-long-random-string"
        env["ALLOWED_HOSTS"] = "example.com"
        env["DB_ENGINE"] = "sqlite3"

        proc = subprocess.run(
            [sys.executable, "-c", "import jasbee_classes.settings"],
            cwd=str(Path(settings.BASE_DIR)),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("ImproperlyConfigured", proc.stderr)

    def test_production_startup_rejects_wildcard_allowed_hosts(self):
        """P2.5: DEBUG=False rejects ALLOWED_HOSTS=*."""
        env = os.environ.copy()
        env.pop("DJANGO_TEST", None)
        env["DEBUG"] = "False"
        env["DJANGO_SECRET_KEY"] = "xK9pL2mQ8vR4nT6wY1zA3bC5dE7fG0hJ2kL4mN6pQ8rS0tU2vW4xY6z"
        env["ALLOWED_HOSTS"] = "*"
        env["DB_ENGINE"] = "sqlite3"

        proc = subprocess.run(
            [sys.executable, "-c", "import jasbee_classes.settings"],
            cwd=str(Path(settings.BASE_DIR)),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("ALLOWED_HOSTS", proc.stderr)

    def test_production_startup_refuses_missing_mysql_password_no_sqlite_fallback(self):
        """P1.4 / V-06: DEBUG=False with MySQL and blank password fails closed (no SQLite fallback)."""
        env = os.environ.copy()
        env.pop("DJANGO_TEST", None)
        env["DEBUG"] = "False"
        env["DJANGO_SECRET_KEY"] = "xK9pL2mQ8vR4nT6wY1zA3bC5dE7fG0hJ2kL4mN6pQ8rS0tU2vW4xY6z"
        env["ALLOWED_HOSTS"] = "example.com"
        env["DB_ENGINE"] = "mysql"
        env["DB_PASSWORD"] = ""
        env["ALLOW_SQLITE_FALLBACK"] = "True"

        proc = subprocess.run(
            [sys.executable, "-c", "import jasbee_classes.settings"],
            cwd=str(Path(settings.BASE_DIR)),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("DB_PASSWORD", proc.stderr)


class Phase6ClosureTests(TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="jasbee_p6_")
        self.superuser = User.objects.create_superuser("p6admin", "p6@example.com", "StrongAdminPass!99")

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_backup_encryption_required_fails_closed_when_key_missing(self):
        """Phase 6B: Production backup refuses to write unencrypted archive if key is absent."""
        with override_settings(BACKUP_REQUIRE_ENCRYPTION=True, BACKUP_ENCRYPTION_KEY=""), \
             patch("backup_restore.utils.backup_engine._backup_root", return_value=self.tmp_dir), \
             patch("backup_restore.utils.backup_engine.dump_mysql_database", side_effect=lambda p: open(p, "w").write("CREATE TABLE x (id INT);")):
            with self.assertRaises(RuntimeError):
                create_backup(user=self.superuser, backup_type="MANUAL")
            # Ensure no plaintext ZIP was left behind
            zips = [f for f in os.listdir(self.tmp_dir) if f.endswith(".zip")]
            self.assertEqual(zips, [])

    def test_backup_encryption_key_invalid_or_reused_secret_rejected_at_startup(self):
        """Phase 6B: Invalid or reused BACKUP_ENCRYPTION_KEY raises ImproperlyConfigured."""
        secret = get_random_secret_key()
        for bad_key in ("not-a-valid-fernet-key", secret):
            env = os.environ.copy()
            env.pop("DJANGO_TEST", None)
            env["DEBUG"] = "False"
            env["DJANGO_SECRET_KEY"] = secret
            env["ALLOWED_HOSTS"] = "example.com"
            env["DB_ENGINE"] = "sqlite3"
            env["BACKUP_ENCRYPTION_KEY"] = bad_key
            proc = subprocess.run(
                [sys.executable, "-c", "import jasbee_classes.settings"],
                cwd=str(Path(settings.BASE_DIR)),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("ImproperlyConfigured", proc.stderr)

    def test_auth_throttle_fails_closed_when_cache_unavailable(self):
        """Phase 6F: In production (DEBUG=False), cache outage blocks login instead of bypassing throttle."""
        with override_settings(DEBUG=False, THROTTLE_FAIL_OPEN=False):
            with patch("core.backends.cache.get", side_effect=ConnectionError("Redis down")):
                user = authenticate(username="p6admin", password="StrongAdminPass!99")
                self.assertIsNone(user)

    def test_legacy_backup_migration_utility_dry_run_and_apply(self):
        """Phase 6D: migrate_legacy_backups encrypts synthetics, verifies, refuses overwrite, preserves originals."""
        src_dir = os.path.join(self.tmp_dir, "src")
        dst_dir = os.path.join(self.tmp_dir, "dst")
        os.makedirs(src_dir, exist_ok=True)
        src_zip = os.path.join(src_dir, "legacy_synthetic.zip")
        with zipfile.ZipFile(src_zip, "w") as zf:
            zf.writestr("database.sql", "CREATE TABLE s (id INT);")

        key = Fernet.generate_key().decode()
        with override_settings(BACKUP_ENCRYPTION_KEY=key):
            # Dry-run creates nothing
            out_dry = io.StringIO()
            call_command("migrate_legacy_backups", "--source-dir", src_dir, "--dest-dir", dst_dir, stdout=out_dry)
            self.assertFalse(os.path.exists(dst_dir))
            self.assertIn("DRY-RUN", out_dry.getvalue())

            # Apply creates verified .enc and preserves original
            out_apply = io.StringIO()
            call_command("migrate_legacy_backups", "--source-dir", src_dir, "--dest-dir", dst_dir, "--apply", stdout=out_apply)
            self.assertTrue(os.path.exists(src_zip))
            migrated = os.path.join(dst_dir, "legacy_synthetic.zip.enc")
            self.assertTrue(os.path.exists(migrated))
            self.assertTrue(is_encrypted_backup(migrated))
            info = validate_backup(migrated)
            self.assertTrue(info["encrypted"])

            # Re-running skips existing file (no overwrite)
            out_rerun = io.StringIO()
            call_command("migrate_legacy_backups", "--source-dir", src_dir, "--dest-dir", dst_dir, "--apply", stdout=out_rerun)
            self.assertIn("overwrite forbidden", out_rerun.getvalue())

    def test_sanitize_logs_utility_counts_only_and_redacts_copy(self):
        """Phase 6D: sanitize_logs reports counts without leaking raw values and preserves original."""
        src_log = os.path.join(self.tmp_dir, "sample.log")
        dst_log = os.path.join(self.tmp_dir, "sample_redacted.log")
        with open(src_log, "w", encoding="utf-8") as f:
            f.write("LOGIN user=alice@example.org DB_PASSWORD=Secret12345\n")
            f.write("STUDENT created name='John Doe' phone=9876543210\n")

        out_dry = io.StringIO()
        call_command("sanitize_logs", "--input", src_log, stdout=out_dry)
        dry_text = out_dry.getvalue()
        self.assertNotIn("alice@example.org", dry_text)
        self.assertNotIn("Secret12345", dry_text)
        self.assertNotIn("John Doe", dry_text)
        self.assertNotIn("9876543210", dry_text)
        self.assertIn("Email occurrences     : 1", dry_text)

        call_command("sanitize_logs", "--input", src_log, "--output", dst_log, "--apply", stdout=io.StringIO())
        self.assertTrue(os.path.exists(src_log))
        redacted = Path(dst_log).read_text(encoding="utf-8")
        self.assertNotIn("Secret12345", redacted)
        self.assertNotIn("alice@example.org", redacted)
        self.assertNotIn("John Doe", redacted)
        self.assertNotIn("9876543210", redacted)

    def test_session_invalidation_on_password_change_and_forced_flush(self):
        """Phase 6E: Password change invalidates existing session; Session.objects.all().delete() clears active sessions."""
        from django.contrib.sessions.models import Session

        c = Client()
        c.force_login(self.superuser)
        self.assertGreaterEqual(Session.objects.count(), 1)
        self.assertEqual(c.get(reverse("dashboard")).status_code, 200)
        old_hash = self.superuser.get_session_auth_hash()

        # Password change changes session auth hash -> existing session is rejected!
        self.superuser.set_password("BrandNewStrongPass!2026")
        self.superuser.save()
        self.assertNotEqual(self.superuser.get_session_auth_hash(), old_hash)
        self.assertEqual(c.get(reverse("dashboard")).status_code, 302)

        # Note: clearsessions only purges EXPIRED sessions; incident response deletes ALL active sessions:
        Session.objects.all().delete()
        self.assertEqual(Session.objects.count(), 0)

    def test_login_redirect_rejects_external_or_scheme_relative_paths(self):
        """CI Semgrep fix: LoginRequiredMiddleware validates and encodes the next URL."""
        from django.contrib.auth.models import AnonymousUser
        from django.test import RequestFactory
        from core.middleware import LoginRequiredMiddleware

        c = Client()
        ok_resp = c.get("/students/")
        self.assertEqual(ok_resp.status_code, 302)
        self.assertEqual(ok_resp["Location"], "/accounts/login/?next=/students/")

        rf = RequestFactory()
        mw = LoginRequiredMiddleware(lambda r: None)
        req = rf.get("/")
        req.user = AnonymousUser()
        req.path = "//evil.example/phish"
        bad_resp = mw(req)
        self.assertEqual(bad_resp.status_code, 302)
        self.assertEqual(bad_resp["Location"], "/accounts/login/")


