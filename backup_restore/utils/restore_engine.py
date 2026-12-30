import json
import logging
import os
import shutil
import stat
import subprocess
import tempfile
import zipfile

from django.conf import settings

from core.security_utils import is_path_within, redact_sensitive_text
from ..models import OperationLog, RestoreRecord
from .backup_engine import (
    _BACKUP_LOCK,
    _db_settings,
    _media_root,
    calculate_file_sha256,
    create_backup,
    decrypt_backup_to_file,
    find_mysql_binary,
    is_encrypted_backup,
)

logger = logging.getLogger("core")

MAX_COMPRESSION_RATIO = 100


class RestoreValidationError(Exception):
    pass


def _max_extracted_bytes():
    return int(getattr(settings, "BACKUP_MAX_EXTRACTED_BYTES", 200 * 1024 * 1024))


def _max_entries():
    return int(getattr(settings, "BACKUP_MAX_ENTRIES", 1000))


def _is_symlink_zipinfo(info):
    mode = info.external_attr >> 16
    return stat.S_ISLNK(mode)


def validate_archive_paths(zf, dest_dir):
    """
    Guarantees that no archive member can write outside dest_dir (Zip-Slip),
    introduce absolute paths / drive letters / null bytes, or unpack symlinks.
    """
    dest_path = os.path.realpath(os.path.abspath(dest_dir))
    for info in zf.infolist():
        member = info.filename
        if "\x00" in member:
            raise RestoreValidationError("Malicious archive detected: null byte in filename.")
        if member.startswith(("/", "\\")) or (len(member) >= 2 and member[1] == ":"):
            raise RestoreValidationError(f"Malicious archive detected: absolute path '{member}'.")
        if _is_symlink_zipinfo(info):
            raise RestoreValidationError(f"Malicious archive detected: symbolic link '{member}' is forbidden.")
        parts = member.replace("\\", "/").split("/")
        if ".." in parts:
            raise RestoreValidationError(f"Malicious archive detected: '{member}' attempts path traversal.")
        member_path = os.path.realpath(os.path.abspath(os.path.join(dest_path, member)))
        if member_path != dest_path and not is_path_within(member_path, dest_path):
            raise RestoreValidationError(f"Malicious archive detected: '{member}' escapes destination directory.")


def _validate_archive_limits(zf):
    """Defends against ZIP bombs and excessive archive entry counts."""
    entries = zf.infolist()
    max_entries = _max_entries()
    if len(entries) > max_entries:
        raise RestoreValidationError(
            f"Archive contains too many entries ({len(entries)} > limit {max_entries})."
        )

    max_bytes = _max_extracted_bytes()
    total_uncompressed = 0
    for info in entries:
        if info.file_size < 0 or info.compress_size < 0:
            raise RestoreValidationError("Archive contains invalid member sizes.")
        total_uncompressed += info.file_size
        if total_uncompressed > max_bytes:
            raise RestoreValidationError(
                f"Archive uncompressed size exceeds allowed limit ({max_bytes} bytes)."
            )
        if info.compress_size > 0 and (info.file_size / info.compress_size) > MAX_COMPRESSION_RATIO:
            raise RestoreValidationError(
                f"Archive member '{info.filename}' exceeds safe compression ratio (possible ZIP bomb)."
            )


def _open_decrypted_zip_path(archive_path, work_dir):
    if is_encrypted_backup(archive_path):
        dec_path = os.path.join(work_dir, "decrypted.zip")
        try:
            decrypt_backup_to_file(archive_path, dec_path)
        except Exception as exc:
            raise RestoreValidationError(f"Failed to decrypt backup archive: {redact_sensitive_text(exc)}") from exc
        return dec_path
    return archive_path


def validate_backup(zip_path):
    """
    Inspects and validates a backup archive (plain .zip or encrypted .zip.enc)
    before any restore operation. Checks integrity, path safety, symlink safety,
    ZIP bomb limits, required components, and metadata.
    """
    if not os.path.exists(zip_path):
        raise RestoreValidationError("The backup file was not found on disk.")

    encrypted = is_encrypted_backup(zip_path)
    work_dir = tempfile.mkdtemp(prefix="jasbee_val_") if encrypted else None
    try:
        inspect_path = _open_decrypted_zip_path(zip_path, work_dir) if encrypted else zip_path
        if not zipfile.is_zipfile(inspect_path):
            raise RestoreValidationError("The file is not a valid ZIP archive.")

        with zipfile.ZipFile(inspect_path, "r") as zf:
            # Validate paths, symlinks, and ZIP bomb limits BEFORE decompressing anything.
            with tempfile.TemporaryDirectory(prefix="jasbee_chk_") as chk_dir:
                validate_archive_paths(zf, chk_dir)
            _validate_archive_limits(zf)

            bad_file = zf.testzip()
            if bad_file:
                raise RestoreValidationError(f"Corrupted file inside archive: {bad_file}")

            names = set(zf.namelist())
            if "database.sql" not in names:
                raise RestoreValidationError("Missing 'database.sql' in backup archive.")

            sql_info = zf.getinfo("database.sql")
            if sql_info.file_size == 0:
                raise RestoreValidationError("'database.sql' inside backup archive is empty.")

            manifest = {}
            manifest_file = (
                "backup_manifest.json"
                if "backup_manifest.json" in names
                else ("manifest.json" if "manifest.json" in names else None)
            )
            if manifest_file:
                try:
                    manifest = json.loads(zf.read(manifest_file).decode("utf-8"))
                except Exception as exc:
                    logger.warning("Could not parse manifest: %s", exc)

            system_info = {}
            if "system_info.json" in names:
                try:
                    system_info = json.loads(zf.read("system_info.json").decode("utf-8"))
                except Exception as exc:
                    logger.warning("Could not parse system_info: %s", exc)

        checksum = calculate_file_sha256(zip_path)
        return {
            "is_valid": True,
            "filename": os.path.basename(zip_path),
            "size_bytes": os.path.getsize(zip_path),
            "checksum_sha256": checksum,
            "system_info": system_info,
            "manifest": manifest,
            "has_media": any(n.startswith("media/") for n in names),
            "encrypted": encrypted,
        }
    finally:
        if work_dir:
            shutil.rmtree(work_dir, ignore_errors=True)


def _run_mysql_restore(sql_path):
    """Executes database restoration from SQL file using mysql binary or PyMySQL fallback."""
    db = _db_settings()
    if "sqlite3" in db["engine"]:
        import sqlite3
        with open(sql_path, "r", encoding="utf-8", errors="replace") as f:
            script = f.read()
        conn = sqlite3.connect(str(db["name"]))
        try:
            conn.executescript(script)
            conn.commit()
        finally:
            conn.close()
        return

    mysql_bin = find_mysql_binary("mysql")
    if mysql_bin:
        env = os.environ.copy()
        env["MYSQL_PWD"] = db["password"]
        cmd = [
            mysql_bin,
            "--host", db["host"],
            "--port", db["port"],
            "--user", db["user"],
            "--default-character-set=utf8mb4",
            db["name"],
        ]
        with open(sql_path, "rb") as f:
            result = subprocess.run(cmd, stdin=f, stderr=subprocess.PIPE, env=env, shell=False)
        if result.returncode != 0:
            err = redact_sensitive_text(result.stderr.decode("utf-8", errors="replace"))
            logger.warning("mysql binary restore failed (%s); trying fallback Python executor.", err[:300])
            _pure_python_mysql_restore(sql_path)
    else:
        _pure_python_mysql_restore(sql_path)


def _pure_python_mysql_restore(sql_path):
    """
    Fallback pure-Python script runner using PyMySQL.
    Logs and raises errors rather than silently swallowing broken SQL statements.
    """
    import pymysql

    db = _db_settings()
    conn = pymysql.connect(
        host=db["host"],
        port=int(db["port"]),
        user=db["user"],
        password=db["password"],
        database=db["name"],
        charset="utf8mb4",
        autocommit=True,
    )
    try:
        with conn.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS=0;")
            with open(sql_path, "r", encoding="utf-8", errors="replace") as f:
                statement = []
                for line_no, line in enumerate(f, 1):
                    stripped = line.strip()
                    if not stripped or stripped.startswith("--") or stripped.startswith("/*"):
                        continue
                    statement.append(line)
                    if stripped.endswith(";"):
                        full_stmt = "".join(statement)
                        try:
                            cur.execute(full_stmt)
                        except Exception as exc:
                            logger.error(
                                "SQL restore error near line %s: %s",
                                line_no,
                                redact_sensitive_text(str(exc))[:200],
                            )
                            raise RuntimeError(f"Database restore failed near line {line_no}.") from exc
                        statement = []
            cur.execute("SET FOREIGN_KEY_CHECKS=1;")
    finally:
        conn.close()


def _safe_extract_archive(archive_path, extract_dir, work_dir):
    zip_to_open = _open_decrypted_zip_path(archive_path, work_dir)
    os.makedirs(extract_dir, exist_ok=True)
    with zipfile.ZipFile(zip_to_open, "r") as zf:
        validate_archive_paths(zf, extract_dir)
        _validate_archive_limits(zf)
        zf.extractall(extract_dir)


def restore_backup(zip_path, user=None, source_backup=None, uploaded_filename="", ip_address=None):
    """
    Restores the complete database and media folder from a validated backup archive.
    Always creates a PRE_RESTORE safety snapshot prior to execution and validates
    both primary and rollback archives before extraction.
    """
    with _BACKUP_LOCK:
        filename = os.path.basename(
            uploaded_filename or (source_backup.filename if source_backup else os.path.basename(zip_path))
        )

        restore_record = RestoreRecord.objects.create(
            source_backup=source_backup,
            uploaded_filename=filename,
            restored_by=user if (user and user.is_authenticated) else None,
            status="IN_PROGRESS",
        )
        OperationLog.objects.create(
            action="RESTORE_STARTED",
            user=(user if user and user.is_authenticated else None),
            ip_address=ip_address,
            backup_file=filename,
            status="IN_PROGRESS",
        )

        try:
            validate_backup(zip_path)
        except RestoreValidationError as exc:
            safe_err = redact_sensitive_text(str(exc))[:500]
            restore_record.status = "FAILED"
            restore_record.notes = f"Validation failed: {safe_err}"
            restore_record.save(update_fields=["status", "notes"])
            OperationLog.objects.create(
                action="RESTORE_FAILED",
                user=(user if user and user.is_authenticated else None),
                ip_address=ip_address,
                backup_file=filename,
                status="FAILED",
                details=safe_err,
            )
            raise

        work_dir = tempfile.mkdtemp(prefix="jasbee_restore_work_")
        safety_record = None
        try:
            logger.info("Creating pre-restore safety snapshot...")
            safety_record = create_backup(user=user, backup_type="PRE_RESTORE", ip_address=ip_address)
            restore_record.safety_backup_path = safety_record.file_path
            restore_record.save(update_fields=["safety_backup_path"])

            extract_dir = os.path.join(work_dir, "extracted")
            _safe_extract_archive(zip_path, extract_dir, work_dir)

            sql_file = os.path.join(extract_dir, "database.sql")
            _run_mysql_restore(sql_file)

            media_dest = _media_root()
            backup_media_src = os.path.join(extract_dir, "media")
            if os.path.isdir(backup_media_src) and is_path_within(backup_media_src, extract_dir):
                if os.path.isdir(media_dest):
                    shutil.rmtree(media_dest, ignore_errors=True)
                shutil.copytree(backup_media_src, media_dest, dirs_exist_ok=True, symlinks=False, ignore_dangling_symlinks=True)

            restore_record.status = "SUCCESS"
            restore_record.notes = f"Restored successfully. Safety snapshot saved as {safety_record.filename}."
            restore_record.save(update_fields=["status", "notes"])

            OperationLog.objects.create(
                action="RESTORE_COMPLETED",
                user=(user if user and user.is_authenticated else None),
                ip_address=ip_address,
                backup_file=filename,
                status="SUCCESS",
                details=f"Safety backup: {safety_record.filename}",
            )
            return restore_record

        except Exception as exc:
            safe_err = redact_sensitive_text(str(exc))[:500]
            logger.error("Restore operation failed: %s. Attempting rollback...", safe_err)
            rollback_status = "Not attempted"

            if safety_record and os.path.exists(safety_record.file_path):
                try:
                    safety_extract = os.path.join(work_dir, "safety_extracted")
                    _safe_extract_archive(safety_record.file_path, safety_extract, work_dir)
                    safety_sql = os.path.join(safety_extract, "database.sql")
                    if os.path.exists(safety_sql):
                        _run_mysql_restore(safety_sql)
                    safety_media = os.path.join(safety_extract, "media")
                    if os.path.isdir(safety_media) and is_path_within(safety_media, safety_extract):
                        media_dest = _media_root()
                        if os.path.isdir(media_dest):
                            shutil.rmtree(media_dest, ignore_errors=True)
                        shutil.copytree(safety_media, media_dest, dirs_exist_ok=True, symlinks=False, ignore_dangling_symlinks=True)
                    rollback_status = "Successful rollback to pre-restore safety snapshot."
                except Exception as roll_exc:
                    rollback_status = (
                        f"Rollback failed: {redact_sensitive_text(roll_exc)[:200]}. "
                        f"Safety snapshot preserved as {safety_record.filename}."
                    )

            restore_record.status = "FAILED"
            restore_record.notes = f"Restore failed: {safe_err}. {rollback_status}"
            restore_record.save(update_fields=["status", "notes"])

            OperationLog.objects.create(
                action="RESTORE_FAILED",
                user=(user if user and user.is_authenticated else None),
                ip_address=ip_address,
                backup_file=filename,
                status="FAILED",
                details=f"Error: {safe_err}. {rollback_status}",
            )
            raise
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)
