import datetime
import hashlib
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import zipfile

import django
from django.apps import apps as django_apps
from django.conf import settings

from core.security_utils import redact_sensitive_text
from ..models import BackupRecord, BackupSchedule, OperationLog

logger = logging.getLogger("core")

BACKUP_FILENAME_PREFIX = "JasbeeClasses_Backup"
ENCRYPTED_MAGIC = b"JASBEE_ENC_V1\n"
_BACKUP_LOCK = threading.Lock()


def _backup_root():
    root = getattr(settings, "BACKUP_ROOT", None)
    if root is None:
        root = os.path.join(settings.BASE_DIR, "backups")
    os.makedirs(root, mode=0o700, exist_ok=True)
    return str(root)


def _media_root():
    media = getattr(settings, "MEDIA_ROOT", None)
    if media is None:
        media = os.path.join(settings.BASE_DIR, "media")
    os.makedirs(media, exist_ok=True)
    return str(media)


def _db_settings():
    db = settings.DATABASES["default"]
    return {
        "engine": db["ENGINE"],
        "name": db["NAME"],
        "user": db.get("USER", ""),
        "password": db.get("PASSWORD", ""),
        "host": db.get("HOST") or "127.0.0.1",
        "port": str(db.get("PORT") or "3306"),
    }


def _get_fernet():
    key = getattr(settings, "BACKUP_ENCRYPTION_KEY", "") or ""
    if not key:
        if getattr(settings, "BACKUP_REQUIRE_ENCRYPTION", False):
            raise RuntimeError(
                "BACKUP_REQUIRE_ENCRYPTION is enabled, but BACKUP_ENCRYPTION_KEY is not configured. "
                "Refusing to create an unencrypted backup."
            )
        return None
    if key == getattr(settings, "SECRET_KEY", ""):
        raise RuntimeError("BACKUP_ENCRYPTION_KEY must be distinct from SECRET_KEY.")
    from cryptography.fernet import Fernet
    return Fernet(key.encode("utf-8") if isinstance(key, str) else key)


def is_encrypted_backup(filepath):
    try:
        with open(filepath, "rb") as f:
            return f.read(len(ENCRYPTED_MAGIC)) == ENCRYPTED_MAGIC
    except OSError:
        return False


def decrypt_backup_to_file(encrypted_path, dest_zip_path):
    fernet = _get_fernet()
    if fernet is None:
        raise RuntimeError(
            "This backup is encrypted, but BACKUP_ENCRYPTION_KEY is not configured."
        )
    with open(encrypted_path, "rb") as src:
        header = src.read(len(ENCRYPTED_MAGIC))
        if header != ENCRYPTED_MAGIC:
            raise RuntimeError("Invalid encrypted backup header.")
        token = src.read()
    plaintext = fernet.decrypt(token)
    with open(dest_zip_path, "wb") as dst:
        dst.write(plaintext)
    _restrict_file_permissions(dest_zip_path)


def _restrict_file_permissions(filepath):
    if os.name != "nt":
        try:
            os.chmod(filepath, stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass


def find_mysql_binary(binary_name="mysqldump"):
    """
    Dynamically discovers MySQL command-line tools across PATH and standard Windows directories.
    """
    ext = ".exe" if os.name == "nt" else ""
    target = f"{binary_name}{ext}"

    found = shutil.which(target) or shutil.which(binary_name)
    if found and os.path.isfile(found):
        return found

    search_dirs = [
        r"C:\Program Files\MySQL\MySQL Server 8.0\bin",
        r"C:\Program Files\MySQL\MySQL Server 8.4\bin",
        r"C:\Program Files\MySQL\MySQL Server 9.0\bin",
        r"C:\Program Files\MySQL\MySQL Server 5.7\bin",
        r"C:\Program Files\MySQL\MySQL Workbench 8.0",
        r"C:\Program Files (x86)\MySQL\MySQL Server 8.0\bin",
        r"C:\xampp\mysql\bin",
        r"C:\mariadb\bin",
    ]
    for directory in search_dirs:
        candidate = os.path.join(directory, target)
        if os.path.isfile(candidate):
            return candidate
    return None


def calculate_file_sha256(filepath):
    """Computes SHA-256 hash of a file."""
    sha256 = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            sha256.update(chunk)
    return sha256.hexdigest()


def get_dir_size_bytes(path):
    """Computes total size of all files inside a directory."""
    if not path or not os.path.isdir(path):
        return 0
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            fp = os.path.join(root, f)
            if os.path.exists(fp) and not os.path.islink(fp):
                total += os.path.getsize(fp)
    return total


def _pure_python_mysql_dump(dest_sql_path):
    """
    Fallback pure-Python logical SQL dump using PyMySQL when mysqldump binary is unavailable.
    Uses PyMySQL's conn.escape() for safe SQL literal encoding (handles NUL, Ctrl-Z, quotes, etc.).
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
        cursorclass=pymysql.cursors.Cursor,
    )

    try:
        with open(dest_sql_path, "w", encoding="utf-8") as out:
            out.write("-- Jasbee Classes Logical Backup (Python Dumper)\n")
            out.write(f"-- Generated: {datetime.datetime.now().isoformat()}\n\n")
            out.write("SET FOREIGN_KEY_CHECKS=0;\n")
            out.write("SET SQL_MODE='NO_AUTO_VALUE_ON_ZERO';\n\n")

            with conn.cursor() as cur:
                cur.execute("SHOW TABLES;")
                tables = [r[0] for r in cur.fetchall()]

                for table in tables:
                    if not re.fullmatch(r"[A-Za-z0-9_$]+", table):
                        raise ValueError(f"Unsafe table identifier encountered during backup: {table!r}")
                    safe_table = table.replace("`", "``")
                    cur.execute(f"SHOW CREATE TABLE `{safe_table}`;")
                    create_sql = cur.fetchone()[1]
                    out.write(f"DROP TABLE IF EXISTS `{safe_table}`;\n")
                    out.write(f"{create_sql};\n\n")

                    # safe_table is sourced from SHOW TABLES and validated against ^[A-Za-z0-9_$]+$
                    cur.execute(f"SELECT * FROM `{safe_table}`;")  # nosec B608
                    rows = cur.fetchall()
                    if rows:
                        cur.execute(f"DESCRIBE `{safe_table}`;")
                        col_names = []
                        for col in cur.fetchall():
                            raw_col = col[0]
                            if not re.fullmatch(r"[A-Za-z0-9_$]+", raw_col):
                                raise ValueError(f"Unsafe column identifier encountered during backup: {raw_col!r}")
                            col_names.append(f"`{raw_col.replace('`', '``')}`")
                        cols_str = ", ".join(col_names)

                        # Both safe_table and col_names are validated MySQL identifiers
                        out.write(f"INSERT INTO `{safe_table}` ({cols_str}) VALUES\n")  # nosec B608
                        row_strings = []
                        for row in rows:
                            vals = [conn.escape(v) for v in row]
                            row_strings.append(f"({', '.join(vals)})")
                        out.write(",\n".join(row_strings))
                        out.write(";\n\n")

            out.write("SET FOREIGN_KEY_CHECKS=1;\n")
    finally:
        conn.close()


def dump_mysql_database(dest_sql_path):
    """
    Creates a consistent logical database backup using mysqldump if available,
    falling back to pure-Python MySQL dumper.
    """
    db = _db_settings()
    if "sqlite3" in db["engine"]:
        import sqlite3
        src = sqlite3.connect(str(db["name"]))
        try:
            with open(dest_sql_path, "w", encoding="utf-8") as out:
                for line in src.iterdump():
                    out.write(f"{line}\n")
        finally:
            src.close()
        return

    mysqldump_bin = find_mysql_binary("mysqldump")
    if mysqldump_bin:
        env = os.environ.copy()
        env["MYSQL_PWD"] = db["password"]
        cmd = [
            mysqldump_bin,
            "--host", db["host"],
            "--port", db["port"],
            "--user", db["user"],
            "--single-transaction",
            "--quick",
            "--routines",
            "--triggers",
            "--events",
            "--default-character-set=utf8mb4",
            db["name"],
        ]
        with open(dest_sql_path, "wb") as f:
            result = subprocess.run(cmd, stdout=f, stderr=subprocess.PIPE, env=env, shell=False)
        if result.returncode != 0:
            err_msg = redact_sensitive_text(result.stderr.decode("utf-8", errors="replace"))
            logger.warning("mysqldump exited with error: %s. Attempting fallback dumper.", err_msg[:300])
            _pure_python_mysql_dump(dest_sql_path)
    else:
        logger.info("mysqldump binary not in PATH; using pure-Python MySQL dumper.")
        _pure_python_mysql_dump(dest_sql_path)

    if not os.path.exists(dest_sql_path) or os.path.getsize(dest_sql_path) == 0:
        raise RuntimeError("Database dump failed: SQL file was not generated or is empty.")


def _build_manifest():
    manifest = {"apps": {}, "generated_at": datetime.datetime.now().isoformat()}
    for app_config in django_apps.get_app_configs():
        models_list = [m.__name__ for m in app_config.get_models()]
        if models_list:
            manifest["apps"][app_config.label] = models_list
    return manifest


def create_backup(user=None, backup_type="MANUAL", ip_address=None):
    """
    Creates a complete project backup archive (database.sql + media + manifest + system_info).
    When BACKUP_ENCRYPTION_KEY is configured, encrypts the archive at rest using Fernet.
    """
    with _BACKUP_LOCK:
        fernet = _get_fernet()
        is_encrypted = fernet is not None
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
        ext = ".zip.enc" if is_encrypted else ".zip"
        filename = f"{BACKUP_FILENAME_PREFIX}_{timestamp}{ext}"
        final_path = os.path.join(_backup_root(), filename)

        record = BackupRecord.objects.create(
            filename=filename,
            file_path=final_path,
            backup_type=backup_type,
            status="IN_PROGRESS",
            created_by=user if (user and user.is_authenticated) else None,
        )
        OperationLog.objects.create(
            action="BACKUP_STARTED",
            user=(user if user and user.is_authenticated else None),
            ip_address=ip_address,
            backup_file=filename,
            status="IN_PROGRESS",
        )

        work_dir = tempfile.mkdtemp(prefix="jasbee_backup_work_")
        try:
            sql_path = os.path.join(work_dir, "database.sql")
            dump_mysql_database(sql_path)
            db_size = os.path.getsize(sql_path)

            media_src = _media_root()
            media_dst = os.path.join(work_dir, "media")
            if os.path.isdir(media_src):
                shutil.copytree(media_src, media_dst, dirs_exist_ok=True, symlinks=False, ignore_dangling_symlinks=True)
            else:
                os.makedirs(media_dst, exist_ok=True)
            media_size = get_dir_size_bytes(media_dst)

            manifest_path = os.path.join(work_dir, "backup_manifest.json")
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(_build_manifest(), f, indent=2)

            system_info_path = os.path.join(work_dir, "system_info.json")
            with open(system_info_path, "w", encoding="utf-8") as f:
                json.dump({
                    "application": "Jasbee Classes",
                    "version": "2.0.0",
                    "django_version": django.get_version(),
                    "python_version": sys.version.split()[0],
                    "db_engine": _db_settings()["engine"].rsplit(".", 1)[-1],
                    "created_at": datetime.datetime.now().isoformat(),
                    "backup_type": backup_type,
                    "created_by": getattr(user, "username", "system") if user else "system",
                    "filename": filename,
                    "encrypted": is_encrypted,
                }, f, indent=2)

            plain_zip_path = final_path if not is_encrypted else os.path.join(work_dir, "plain.zip")
            with zipfile.ZipFile(plain_zip_path, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
                for root, _, files in os.walk(work_dir):
                    for fname in files:
                        full_p = os.path.join(root, fname)
                        if os.path.abspath(full_p) == os.path.abspath(plain_zip_path):
                            continue
                        if os.path.islink(full_p):
                            continue
                        arcname = os.path.relpath(full_p, work_dir)
                        zf.write(full_p, arcname)

            if is_encrypted:
                with open(plain_zip_path, "rb") as src:
                    encrypted_payload = fernet.encrypt(src.read())
                with open(final_path, "wb") as dst:
                    dst.write(ENCRYPTED_MAGIC + encrypted_payload)

            _restrict_file_permissions(final_path)

            total_size = os.path.getsize(final_path)
            checksum = calculate_file_sha256(final_path)

            record.size_bytes = total_size
            record.database_size_bytes = db_size
            record.media_size_bytes = media_size
            record.checksum_sha256 = checksum
            record.status = "SUCCESS"
            record.save(update_fields=["size_bytes", "database_size_bytes", "media_size_bytes", "checksum_sha256", "status"])

            OperationLog.objects.create(
                action="BACKUP_COMPLETED",
                user=(user if user and user.is_authenticated else None),
                ip_address=ip_address,
                backup_file=filename,
                status="SUCCESS",
                details=f"Size: {record.size_display}, Encrypted: {is_encrypted}, Checksum: {checksum[:12]}...",
            )

            _enforce_retention()
            return record

        except Exception as exc:
            safe_err = redact_sensitive_text(str(exc))[:500]
            logger.error("Backup creation failed: %s", safe_err)
            record.status = "FAILED"
            record.error_message = safe_err
            record.save(update_fields=["status", "error_message"])
            OperationLog.objects.create(
                action="BACKUP_FAILED",
                user=(user if user and user.is_authenticated else None),
                ip_address=ip_address,
                backup_file=filename,
                status="FAILED",
                details=safe_err,
            )
            if os.path.exists(final_path):
                try:
                    os.remove(final_path)
                except OSError:
                    pass
            raise
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)


def _enforce_retention():
    """
    Deletes oldest successful backups exceeding retention_count.
    Guarantees that the only remaining valid backup is never deleted.
    """
    schedule = BackupSchedule.get_solo()
    keep_count = schedule.retention_count or 30

    successful_backups = list(BackupRecord.objects.filter(status="SUCCESS").order_by("-created_at"))
    if len(successful_backups) <= keep_count:
        return

    for old_record in successful_backups[keep_count:]:
        if len(successful_backups) > 1 and os.path.exists(old_record.file_path):
            try:
                os.remove(old_record.file_path)
            except OSError:
                pass
        old_record.delete()
