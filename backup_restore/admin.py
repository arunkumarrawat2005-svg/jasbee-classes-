from django.contrib import admin

from .models import BackupRecord, RestoreRecord, BackupSchedule, OperationLog


@admin.register(BackupRecord)
class BackupRecordAdmin(admin.ModelAdmin):
    list_display = ("filename", "backup_type", "status", "size_display", "created_by", "created_at")
    list_filter = ("status", "backup_type")
    search_fields = ("filename",)
    readonly_fields = ("filename", "file_path", "size_bytes", "created_at")


@admin.register(RestoreRecord)
class RestoreRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "uploaded_filename", "status", "restored_by", "restored_at")
    list_filter = ("status",)


@admin.register(BackupSchedule)
class BackupScheduleAdmin(admin.ModelAdmin):
    list_display = ("frequency", "is_active", "retention_count", "last_run_at")


@admin.register(OperationLog)
class OperationLogAdmin(admin.ModelAdmin):
    list_display = ("action", "user", "status", "timestamp", "backup_file")
    list_filter = ("action", "status")
    readonly_fields = [f.name for f in OperationLog._meta.fields]
