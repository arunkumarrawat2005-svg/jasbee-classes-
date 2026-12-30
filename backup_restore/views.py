import os
import shutil
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.security_utils import (
    get_client_ip,
    is_path_within,
    redact_sensitive_text,
    safe_attachment_filename,
)
from .models import BackupRecord, BackupSchedule, OperationLog, RestoreRecord
from .permissions import superuser_required
from .utils.backup_engine import _backup_root, create_backup, find_mysql_binary
from .utils.restore_engine import RestoreValidationError, restore_backup, validate_backup


def _uploads_tmp_dir():
    upload_dir = os.path.join(_backup_root(), "_uploads_tmp")
    os.makedirs(upload_dir, mode=0o700, exist_ok=True)
    return upload_dir


def _validate_custom_destination(custom_dest):
    """
    Validates optional backup copy destination strictly against BACKUP_ALLOWED_DIRS.
    Rejects traversal, null bytes, and unapproved arbitrary OS paths.
    """
    if not custom_dest:
        return None, None
    if "\x00" in custom_dest:
        return None, "Invalid backup destination path."
    parts = custom_dest.replace("\\", "/").split("/")
    if ".." in parts:
        return None, "Directory traversal ('..') is not allowed in backup destination."

    allowed_dirs = getattr(settings, "BACKUP_ALLOWED_DIRS", []) or []
    if not allowed_dirs:
        return None, (
            "Custom backup destination is disabled until approved directories are configured "
            "in BACKUP_ALLOWED_DIRS."
        )

    try:
        resolved_dest = Path(custom_dest).resolve(strict=False)
    except (OSError, ValueError):
        return None, "Invalid backup destination path."

    if not any(is_path_within(resolved_dest, allowed) for allowed in allowed_dirs):
        return None, "Destination directory is not in the approved BACKUP_ALLOWED_DIRS list."

    return str(resolved_dest), None


def _get_system_health():
    """
    Evaluates system and database status without leaking raw DB credentials or
    detailed internal exceptions.
    """
    db = settings.DATABASES["default"]
    engine = db.get("ENGINE", "")
    issues = []

    if "sqlite3" in engine:
        mysqldump_found = False
        mysql_found = False
        db_name_display = os.path.basename(str(db.get("NAME", "db.sqlite3")))
        db_connected = False
        try:
            from django.db import connection
            connection.ensure_connection()
            db_connected = True
        except Exception:
            issues.append("Local database connection error.")
    else:
        mysqldump_found = find_mysql_binary("mysqldump") is not None
        mysql_found = find_mysql_binary("mysql") is not None
        db_name_display = db.get("NAME", "")
        db_connected = False
        try:
            import pymysql
            conn = pymysql.connect(
                host=db.get("HOST", "127.0.0.1"),
                port=int(db.get("PORT", 3306)),
                user=db["USER"],
                password=db["PASSWORD"],
                database=db["NAME"],
                connect_timeout=3,
            )
            conn.close()
            db_connected = True
        except Exception:
            issues.append("Database connection failed. Check database service and credentials.")

    root_writable = os.access(_backup_root(), os.W_OK)
    if not root_writable:
        issues.append("Backup storage directory is not writable.")

    last_success = BackupRecord.objects.filter(status="SUCCESS").first()
    has_backup = last_success is not None

    if not db_connected:
        health = "critical"
    elif not root_writable or not has_backup:
        health = "attention"
    else:
        health = "healthy"

    return {
        "health": health,
        "db_connected": db_connected,
        "db_name": db_name_display,
        "db_host": db.get("HOST", "local"),
        "mysqldump_found": mysqldump_found,
        "mysql_found": mysql_found,
        "last_backup": last_success,
        "issues": issues,
    }


@superuser_required
def dashboard(request):
    health_info = _get_system_health()
    backups = BackupRecord.objects.filter(status="SUCCESS")
    all_backups = BackupRecord.objects.all()[:15]
    total_size = sum(b.size_bytes for b in backups)

    try:
        disk = shutil.disk_usage(_backup_root())
        storage_free = disk.free
        storage_total = disk.total
    except OSError:
        storage_free = storage_total = None

    schedule = BackupSchedule.get_solo()
    context = {
        "health_info": health_info,
        "total_backups": backups.count(),
        "last_backup": health_info["last_backup"],
        "last_restore": RestoreRecord.objects.filter(status="SUCCESS").first(),
        "total_size_display": BackupRecord(size_bytes=total_size).size_display,
        "storage_free": storage_free,
        "storage_total": storage_total,
        "schedule": schedule,
        "recent_backups": all_backups,
        "recent_logs": OperationLog.objects.all()[:10],
    }
    return render(request, "backup_restore/dashboard.html", context)


@superuser_required
@require_POST
def create_backup_view(request):
    custom_dest_raw = request.POST.get("custom_destination", "").strip()
    approved_dest, dest_error = _validate_custom_destination(custom_dest_raw)
    if dest_error:
        messages.error(request, dest_error)
        return redirect("backup_restore:dashboard")

    try:
        record = create_backup(
            user=request.user,
            backup_type="MANUAL",
            ip_address=get_client_ip(request),
        )
        copied_msg = ""
        if approved_dest:
            try:
                os.makedirs(approved_dest, mode=0o700, exist_ok=True)
                dest_path = os.path.join(approved_dest, safe_attachment_filename(record.filename))
                if is_path_within(dest_path, approved_dest):
                    shutil.copy2(record.file_path, dest_path)
                    copied_msg = " and saved a verified copy to the approved destination directory"
            except Exception:
                copied_msg = " (Note: Could not copy to destination directory; saved in standard backups folder)"
        messages.success(
            request,
            f"Backup created successfully: {record.filename} ({record.size_display}){copied_msg}.",
        )
    except Exception as exc:
        messages.error(request, f"Backup creation failed: {redact_sensitive_text(exc)[:200]}")
    return redirect("backup_restore:dashboard")


@superuser_required
def backup_history(request):
    qs = BackupRecord.objects.all()

    search = request.GET.get("q", "").strip()
    if search:
        qs = qs.filter(filename__icontains=search)

    btype = request.GET.get("type", "").strip()
    if btype in {"MANUAL", "SCHEDULED", "PRE_RESTORE", "UPLOADED"}:
        qs = qs.filter(backup_type=btype)

    sort = request.GET.get("sort", "-created_at")
    allowed_sorts = {"created_at", "-created_at", "size_bytes", "-size_bytes", "filename", "-filename"}
    if sort in allowed_sorts:
        qs = qs.order_by(sort)

    return render(request, "backup_restore/history.html", {
        "backups": qs,
        "search": search,
        "btype": btype,
        "sort": sort,
    })


@superuser_required
def download_backup(request, pk):
    record = get_object_or_404(BackupRecord, pk=pk, status="SUCCESS")
    if not is_path_within(record.file_path, _backup_root()) or not os.path.isfile(record.file_path):
        raise Http404("Backup file no longer exists on disk.")

    safe_name = safe_attachment_filename(record.filename, default="backup.zip")
    OperationLog.objects.create(
        action="BACKUP_DOWNLOADED",
        user=request.user,
        ip_address=get_client_ip(request),
        backup_file=safe_name,
        status="SUCCESS",
    )
    response = FileResponse(open(record.file_path, "rb"), as_attachment=True, filename=safe_name)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "no-store, private"
    return response


@superuser_required
def validate_backup_view(request, pk):
    record = get_object_or_404(BackupRecord, pk=pk)
    if not is_path_within(record.file_path, _backup_root()):
        messages.error(request, "Backup path is outside approved storage.")
        return redirect("backup_restore:history")
    try:
        info = validate_backup(record.file_path)
        messages.success(
            request,
            f"Backup archive '{record.filename}' is valid. "
            f"Database SQL and media components are intact. Checksum: {info['checksum_sha256'][:16]}...",
        )
    except RestoreValidationError as exc:
        messages.error(request, f"Backup validation failed: {redact_sensitive_text(exc)[:200]}")
    return redirect("backup_restore:history")


@superuser_required
@require_POST
def delete_backup(request, pk):
    record = get_object_or_404(BackupRecord, pk=pk)
    if not is_path_within(record.file_path, _backup_root()):
        messages.error(request, "Backup path is outside approved storage.")
        return redirect("backup_restore:history")

    if os.path.exists(record.file_path):
        try:
            os.remove(record.file_path)
        except OSError:
            messages.error(request, "Could not delete backup file from disk.")
            return redirect("backup_restore:history")

    OperationLog.objects.create(
        action="BACKUP_DELETED",
        user=request.user,
        ip_address=get_client_ip(request),
        backup_file=safe_attachment_filename(record.filename),
        status="SUCCESS",
    )
    record.delete()
    messages.success(request, "Backup record and archive file deleted.")
    return redirect("backup_restore:history")


@superuser_required
def upload_backup(request):
    """Upload and validate backup archive (.zip or .zip.enc) for restoration."""
    if request.method == "POST" and request.FILES.get("backup_file"):
        uploaded = request.FILES["backup_file"]
        display_name = safe_attachment_filename(uploaded.name, default="uploaded_backup.zip")
        lower_name = display_name.lower()

        if not (lower_name.endswith(".zip") or lower_name.endswith(".zip.enc")):
            messages.error(request, "Invalid file format. Please upload a valid .zip or .zip.enc backup file.")
            return redirect("backup_restore:upload")

        max_upload = int(getattr(settings, "BACKUP_MAX_UPLOAD_BYTES", 50 * 1024 * 1024))
        if uploaded.size > max_upload:
            messages.error(request, f"Backup archive exceeds maximum upload size ({max_upload // (1024 * 1024)} MB).")
            return redirect("backup_restore:upload")

        upload_dir = _uploads_tmp_dir()
        ext = ".zip.enc" if lower_name.endswith(".zip.enc") else ".zip"
        # Always generate a server-controlled UUID filename to prevent path traversal / overwrite.
        temp_path = os.path.join(upload_dir, f"{uuid.uuid4().hex}{ext}")
        with open(temp_path, "wb") as dest:
            for chunk in uploaded.chunks():
                dest.write(chunk)

        try:
            info = validate_backup(temp_path)
        except RestoreValidationError as exc:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            messages.error(request, f"Validation failed: {redact_sensitive_text(exc)[:200]}")
            return redirect("backup_restore:upload")

        request.session["pending_restore_path"] = temp_path
        request.session["pending_restore_name"] = display_name
        return render(request, "backup_restore/restore_confirm.html", {
            "filename": display_name,
            "system_info": info.get("system_info", {}),
            "manifest": info.get("manifest", {}),
            "checksum": info.get("checksum_sha256", ""),
            "has_media": info.get("has_media", False),
        })

    return render(request, "backup_restore/upload_restore.html")


@superuser_required
@require_POST
def confirm_restore(request):
    """Executes validated restore with pre-restore safety snapshot."""
    temp_path = request.session.get("pending_restore_path")
    filename = safe_attachment_filename(request.session.get("pending_restore_name", ""), default="uploaded.zip")

    if not temp_path or not is_path_within(temp_path, _uploads_tmp_dir()) or not os.path.isfile(temp_path):
        request.session.pop("pending_restore_path", None)
        request.session.pop("pending_restore_name", None)
        messages.error(request, "Upload session expired or invalid. Please re-upload the backup file.")
        return redirect("backup_restore:upload")

    try:
        restore_backup(
            temp_path,
            user=request.user,
            uploaded_filename=filename,
            ip_address=get_client_ip(request),
        )
        messages.success(request, "Database and media restored successfully. A safety snapshot was saved before restoring.")
    except Exception as exc:
        messages.error(request, f"Restore failed: {redact_sensitive_text(exc)[:200]}")
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass
        request.session.pop("pending_restore_path", None)
        request.session.pop("pending_restore_name", None)

    return redirect("backup_restore:history")


@superuser_required
def restore_from_history(request, pk):
    """Restores directly from an existing backup in history."""
    record = get_object_or_404(BackupRecord, pk=pk, status="SUCCESS")
    if not is_path_within(record.file_path, _backup_root()):
        messages.error(request, "Backup path is outside approved storage.")
        return redirect("backup_restore:history")

    if request.method == "POST":
        try:
            restore_backup(
                record.file_path,
                user=request.user,
                source_backup=record,
                uploaded_filename=record.filename,
                ip_address=get_client_ip(request),
            )
            messages.success(request, f"Restored successfully from '{record.filename}'. Safety snapshot created.")
        except Exception as exc:
            messages.error(request, f"Restore failed: {redact_sensitive_text(exc)[:200]}")
        return redirect("backup_restore:history")

    try:
        info = validate_backup(record.file_path)
    except RestoreValidationError as exc:
        messages.error(request, f"Backup validation failed: {redact_sensitive_text(exc)[:200]}")
        return redirect("backup_restore:history")

    return render(request, "backup_restore/restore_confirm.html", {
        "filename": record.filename,
        "system_info": info.get("system_info", {}),
        "manifest": info.get("manifest", {}),
        "checksum": info.get("checksum_sha256", ""),
        "from_history_pk": record.pk,
    })


@superuser_required
def scheduler_settings(request):
    schedule = BackupSchedule.get_solo()
    allowed_freqs = {choice[0] for choice in BackupSchedule.FREQUENCY_CHOICES}
    if request.method == "POST":
        schedule.is_active = request.POST.get("is_active") == "on"
        freq = request.POST.get("frequency", schedule.frequency)
        if freq in allowed_freqs:
            schedule.frequency = freq
        run_time = request.POST.get("run_time", "").strip()
        if run_time:
            schedule.run_time = run_time
        try:
            retention = int(request.POST.get("retention_count", schedule.retention_count))
            schedule.retention_count = max(1, min(retention, 365))
        except ValueError:
            pass
        schedule.save()
        OperationLog.objects.create(
            action="SCHEDULER_UPDATED",
            user=request.user,
            ip_address=get_client_ip(request),
            status="SUCCESS",
            details=f"Active={schedule.is_active}, Freq={schedule.frequency}, Retain={schedule.retention_count}",
        )
        messages.success(request, "Backup schedule settings saved.")
        return redirect("backup_restore:scheduler")

    return render(request, "backup_restore/scheduler.html", {"schedule": schedule})
