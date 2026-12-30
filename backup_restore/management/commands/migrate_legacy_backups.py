"""
Controlled legacy unencrypted backup migration utility.

Encrypts existing `.zip` backups into `.zip.enc` using Fernet (`BACKUP_ENCRYPTION_KEY`),
validates integrity and decryptability of every migrated copy, enforces restricted
permissions (0600 on POSIX), refuses to overwrite existing files, and ALWAYS
preserves original source files intact until an authorized operator removes them.
"""

import hashlib
import os
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from backup_restore.utils.backup_engine import ENCRYPTED_MAGIC, calculate_file_sha256
from backup_restore.utils.restore_engine import RestoreValidationError, validate_backup


def _sha256_prefix(path):
    return calculate_file_sha256(path)[:12]


class Command(BaseCommand):
    help = "Safely encrypt legacy unencrypted .zip backup archives into .zip.enc (preserves originals)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--source-dir",
            required=True,
            help="Directory containing legacy unencrypted .zip backup archives.",
        )
        parser.add_argument(
            "--dest-dir",
            required=True,
            help="Restricted destination directory for newly encrypted .zip.enc archives.",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Actually write encrypted copies (default is safe --dry-run preview).",
        )
        parser.add_argument(
            "--no-verify",
            action="store_true",
            help="Skip post-encryption decryption/integrity verification (not recommended).",
        )

    def handle(self, *args, **options):
        source_dir = Path(options["source_dir"]).resolve()
        dest_dir = Path(options["dest_dir"]).resolve()
        apply_changes = options["apply"]
        verify_after = not options["no_verify"]

        if not source_dir.is_dir():
            raise CommandError(f"Source directory does not exist: {source_dir}")
        if source_dir == dest_dir:
            raise CommandError("Destination directory must differ from source directory.")

        key = (getattr(settings, "BACKUP_ENCRYPTION_KEY", "") or "").strip()
        if not key:
            raise CommandError(
                "BACKUP_ENCRYPTION_KEY is not configured. Set a valid Fernet key in the environment "
                "before running migration."
            )
        if key == getattr(settings, "SECRET_KEY", ""):
            raise CommandError("BACKUP_ENCRYPTION_KEY must be distinct from DJANGO_SECRET_KEY.")
        try:
            fernet = Fernet(key.encode("utf-8"))
        except Exception as exc:
            raise CommandError("BACKUP_ENCRYPTION_KEY is not a valid Fernet key.") from exc

        legacy_zips = sorted(p for p in source_dir.rglob("*.zip") if p.is_file() and not p.is_symlink())
        if not legacy_zips:
            self.stdout.write("No legacy .zip archives found in source directory.")
            return

        mode = "APPLY" if apply_changes else "DRY-RUN"
        self.stdout.write(f"=== Legacy Backup Migration ({mode}) ===")
        self.stdout.write(f"Found {len(legacy_zips)} candidate archive(s). Originals will NOT be modified or deleted.")

        if apply_changes:
            os.makedirs(dest_dir, mode=0o700, exist_ok=True)

        migrated = 0
        skipped = 0
        failed = 0

        for src in legacy_zips:
            rel = src.relative_to(source_dir)
            dest_name = f"{rel.as_posix().replace('/', '__')}.enc"
            dest_path = dest_dir / dest_name
            src_size = src.stat().st_size

            if not zipfile.is_zipfile(src):
                self.stdout.write(f"[SKIP] {rel.name} (not a valid ZIP)")
                skipped += 1
                continue

            if dest_path.exists():
                self.stdout.write(f"[SKIP] {rel.name} -> destination already exists (overwrite forbidden)")
                skipped += 1
                continue

            if not apply_changes:
                self.stdout.write(
                    f"[DRY-RUN] Would encrypt {rel.name} ({src_size} B, sha256={_sha256_prefix(src)}...) -> {dest_name}"
                )
                migrated += 1
                continue

            tmp_out = dest_path.with_suffix(dest_path.suffix + ".tmp")
            try:
                with open(src, "rb") as f_in:
                    plaintext = f_in.read()
                ciphertext = fernet.encrypt(plaintext)
                with open(tmp_out, "wb") as f_out:
                    f_out.write(ENCRYPTED_MAGIC + ciphertext)

                if os.name != "nt":
                    os.chmod(tmp_out, stat.S_IRUSR | stat.S_IWUSR)

                if verify_after:
                    # Verify encrypted copy decrypts cleanly and passes archive validation.
                    with tempfile.TemporaryDirectory(prefix="jasbee_mig_chk_") as td:
                        dec_check = Path(td) / "check.zip"
                        with open(tmp_out, "rb") as f_enc:
                            hdr = f_enc.read(len(ENCRYPTED_MAGIC))
                            if hdr != ENCRYPTED_MAGIC:
                                raise RuntimeError("Header verification failed.")
                            dec_bytes = fernet.decrypt(f_enc.read())
                        if hashlib.sha256(dec_bytes).digest() != hashlib.sha256(plaintext).digest():
                            raise RuntimeError("Decrypted payload SHA-256 mismatch.")
                        dec_check.write_bytes(dec_bytes)
                        try:
                            info = validate_backup(str(dec_check))
                            val_note = f"validated (entries={len(info.get('manifest', {}).get('apps', {}))} apps)"
                        except RestoreValidationError:
                            val_note = "integrity verified (SHA-256 exact match; legacy schema)"
                else:
                    val_note = "verification skipped"

                os.replace(tmp_out, dest_path)
                self.stdout.write(
                    self.style.SUCCESS(
                        f"[OK] {rel.name} -> {dest_name} ({dest_path.stat().st_size} B, "
                        f"sha256={_sha256_prefix(dest_path)}..., {val_note})"
                    )
                )
                migrated += 1
            except Exception as exc:
                if tmp_out.exists():
                    try:
                        tmp_out.unlink()
                    except OSError:
                        pass
                self.stderr.write(self.style.ERROR(f"[FAIL] {rel.name}: {exc}"))
                failed += 1

        self.stdout.write(
            f"Summary ({mode}): migrated={migrated}, skipped={skipped}, failed={failed}. Originals preserved."
        )
        if failed:
            raise CommandError(f"Migration completed with {failed} failure(s).")
