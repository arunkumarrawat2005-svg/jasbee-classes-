import json
import os
import shutil
import tempfile
import zipfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from backup_restore.models import BackupRecord, BackupSchedule, OperationLog, RestoreRecord
from backup_restore.utils.backup_engine import (
    _enforce_retention, calculate_file_sha256, create_backup
)
from backup_restore.utils.restore_engine import (
    RestoreValidationError, restore_backup, validate_archive_paths, validate_backup
)

User = get_user_model()


class BackupRestoreTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser("admin", "admin@jasbee.local", "password123")
        self.client.force_login(self.admin)
        self.test_dir = tempfile.mkdtemp(prefix="jasbee_test_backups_")

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    @patch("backup_restore.utils.backup_engine.dump_mysql_database")
    def test_create_backup_archive_structure(self, mock_dump):
        """Backup creates a valid ZIP containing database.sql, media, system_info, manifest, and sha256."""
        # Mock database dump writing simple SQL
        def fake_dump(dest_path):
            with open(dest_path, "w", encoding="utf-8") as f:
                f.write("-- Test SQL Dump\nCREATE TABLE test_tbl (id INT);\n")
        mock_dump.side_effect = fake_dump

        with patch("backup_restore.utils.backup_engine._backup_root", return_value=self.test_dir):
            record = create_backup(user=self.admin, backup_type="MANUAL")

            self.assertEqual(record.status, "SUCCESS")
            self.assertTrue(os.path.exists(record.file_path))
            self.assertTrue(bool(record.checksum_sha256))

            # Verify contents of ZIP
            with zipfile.ZipFile(record.file_path, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("database.sql", names)
                self.assertIn("backup_manifest.json", names)
                self.assertIn("system_info.json", names)

                sys_info = json.loads(zf.read("system_info.json").decode("utf-8"))
                self.assertEqual(sys_info["application"], "Jasbee Classes")

    def test_validate_backup_detects_corrupt_and_missing_files(self):
        """validate_backup rejects invalid archives and missing database.sql."""
        bad_zip = os.path.join(self.test_dir, "bad.zip")
        with open(bad_zip, "w") as f:
            f.write("not a zip file")

        with self.assertRaises(RestoreValidationError):
            validate_backup(bad_zip)

        # Missing database.sql
        missing_db_zip = os.path.join(self.test_dir, "missing_db.zip")
        with zipfile.ZipFile(missing_db_zip, "w") as zf:
            zf.writestr("test.txt", "hello")

        with self.assertRaises(RestoreValidationError):
            validate_backup(missing_db_zip)

    def test_zip_slip_path_traversal_protection(self):
        """Malicious archives with path traversal elements are rejected."""
        malicious_zip = os.path.join(self.test_dir, "malicious.zip")
        with zipfile.ZipFile(malicious_zip, "w") as zf:
            zf.writestr("../evil.txt", "malicious payload")

        dest_dir = os.path.join(self.test_dir, "extract_target")
        os.makedirs(dest_dir, exist_ok=True)

        with zipfile.ZipFile(malicious_zip, "r") as zf:
            with self.assertRaises(RestoreValidationError):
                validate_archive_paths(zf, dest_dir)

    def test_retention_policy_never_deletes_last_backup(self):
        """Retention auto-cleans old backups but never deletes the only remaining backup."""
        schedule = BackupSchedule.get_solo()
        schedule.retention_count = 2
        schedule.save()

        # Create dummy backup files & records
        p1 = os.path.join(self.test_dir, "backup1.zip")
        with open(p1, "w") as f:
            f.write("test")
        b1 = BackupRecord.objects.create(filename="backup1.zip", file_path=p1, status="SUCCESS")

        _enforce_retention()
        # Still exists
        self.assertTrue(BackupRecord.objects.filter(pk=b1.pk).exists())
        self.assertTrue(os.path.exists(p1))
