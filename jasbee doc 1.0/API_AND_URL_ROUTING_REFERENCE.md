# Jasbee Classes — URL Routing & View Reference (v1.0)

This reference lists all URL routes, view functions, names, HTTP methods, and permission requirements across the **Jasbee Classes Management System**.

---

## 1. Authentication & System Core

| URL Pattern | View Function / Class | Route Name | Description |
| :--- | :--- | :--- | :--- |
| `/accounts/login/` | `auth_views.LoginView` | `login` | Administrator authentication portal |
| `/accounts/logout/` | `auth_views.LogoutView` | `logout` | Session termination |
| `/accounts/password_change/` | `auth_views.PasswordChangeView`| `password_change`| Password change form |
| `/admin/` | `admin.site.urls` | `admin:index` | Django administrative interface |

---

## 2. Core Module (Students & Fees)

### Students
| URL Pattern | View Function | Route Name | Description |
| :--- | :--- | :--- | :--- |
| `/` | `views.dashboard` | `dashboard` | Central management dashboard |
| `/students/` | `views.student_list` | `student_list` | Student directory & search |
| `/students/add/` | `views.student_create` | `student_create` | Add new student profile |
| `/students/export/` | `views.export_students` | `export_students` | Export student records (CSV) |
| `/students/<student_id>/` | `views.student_detail` | `student_detail` | Detailed student profile |
| `/students/<student_id>/edit/` | `views.student_edit` | `student_edit` | Edit student profile |
| `/students/<student_id>/delete/` | `views.student_delete`| `student_delete`| Deactivate / soft delete |
| `/students/<student_id>/payment/` | `views.student_payment_page`| `student_payment_page`| Dedicated fee collection page |
| `/students/<student_id>/fee-cycles/add/`| `views.fee_cycle_create`| `fee_cycle_create`| Add next cycle for student |
| `/students/<student_id>/cancel-due/` | `views.cancel_due` | `cancel_due` | Waive outstanding balance |

### Fee Cycles & Payments
| URL Pattern | View Function | Route Name | Description |
| :--- | :--- | :--- | :--- |
| `/fees/current/` | `views.current_fees` | `current_fees` | Current billing period list |
| `/fees/due/` | `views.due_payments` | `due_payments` | Defaulters & outstanding dues |
| `/fees/cycles/` | `views.fee_cycles` | `fee_cycles` | All fee cycles overview |
| `/fees/removed-cycles/` | `views.removed_cycles`| `removed_cycles` | Soft-deleted cycles trash bin |
| `/fees/cycles/<cycle_id>/edit/` | `views.fee_cycle_edit`| `fee_cycle_edit` | Edit cycle fee / date bounds |
| `/fees/cycles/<cycle_id>/delete/` | `views.fee_cycle_delete`| `fee_cycle_delete`| Move cycle to trash |
| `/fees/cycles/<cycle_id>/restore/`| `views.fee_cycle_restore`| `fee_cycle_restore`| Restore soft-deleted cycle |
| `/fees/cycles/<cycle_id>/purge/` | `views.fee_cycle_purge`| `fee_cycle_purge` | Permanently remove cycle |
| `/payments/` | `views.payment_list` | `payment_list` | Transaction audit ledger |
| `/payments/record/` | `views.record_payment` | `record_payment` | Global payment recording modal |
| `/payments/<id>/receipt/` | `views.payment_receipt`| `payment_receipt`| Web receipt view |
| `/payments/<id>/receipt/pdf/`| `views.payment_receipt_pdf_view`| `payment_receipt_pdf`| Download PDF payment receipt |

### Reports & Settings
| URL Pattern | View Function | Route Name | Description |
| :--- | :--- | :--- | :--- |
| `/reports/` | `views.reports_hub` | `reports_hub` | Reports landing page |
| `/reports/students/` | `views.report_students`| `report_students`| Student directory reporting |
| `/reports/fees/` | `views.report_fees` | `report_fees` | Fee cycle collection report |
| `/reports/balance-sheet/` | `views.balance_sheet` | `balance_sheet` | Interactive balance sheet |
| `/reports/balance-sheet/export/<fmt>/`| `views.balance_sheet_export`| `balance_sheet_export`| Export balance sheet (XLSX/PDF)|
| `/reminders/log/` | `views.reminder_log_list`| `reminder_log`| Reminders dispatch audit log |
| `/reminders/send-now/` | `views.send_reminders_now`| `send_reminders_now`| Manually trigger reminder dispatch |
| `/settings/reminders/` | `views.reminder_settings`| `reminder_settings`| Reminder rules & config |
| `/settings/system/` | `views.system_settings_view`| `system_settings`| Institute branding & defaults |

---

## 3. Seating Module

| URL Pattern | View Function | Route Name | Description |
| :--- | :--- | :--- | :--- |
| `/seats/map/` | `views.seat_map` | `seat_map` | Visual grid seat occupancy map |
| `/seats/<seat_id>/assign/` | `views.assign_seat` | `assign_seat` | Assign student to seat |
| `/seats/<seat_id>/unassign/` | `views.unassign_seat` | `unassign_seat` | Free occupied seat |
| `/seats/export/` | `views.seat_plan_export`| `seat_plan_export`| Export layout to Excel (.xlsx) |
| `/seats/import/` | `views.seat_plan_import`| `seat_plan_import`| Import hall layout from Excel |

---

## 4. Attendance Module

| URL Pattern | View Function | Route Name | Description |
| :--- | :--- | :--- | :--- |
| `/attendance/` | `views.dashboard` | `attendance:dashboard` | Attendance metrics & quick summary |
| `/attendance/mark/` | `views.mark_attendance`| `attendance:mark` | Daily attendance marking & bulk action |
| `/attendance/records/` | `views.records_list` | `attendance:records` | Attendance log & filter table |
| `/attendance/monthly-report/`| `views.monthly_report`| `attendance:monthly_report`| Monthly percentage (%) analytics |
| `/attendance/export/<fmt>/` | `views.export_list` | `attendance:export_list` | Export records (CSV, XLSX, PDF) |

---

## 5. Backup & Restore Module

| URL Pattern | View Function | Route Name | Description |
| :--- | :--- | :--- | :--- |
| `/backup-restore/` | `views.dashboard` | `backup_restore:dashboard` | Backup center overview |
| `/backup-restore/create/` | `views.create_backup_view`| `backup_restore:create` | Create new full backup archive |
| `/backup-restore/download/<id>/`| `views.download_backup_view`| `backup_restore:download`| Download `.zip` archive |
| `/backup-restore/restore/<id>/` | `views.restore_backup_view`| `backup_restore:restore` | Restore selected backup archive |
| `/backup-restore/upload-restore/`| `views.upload_restore_view`| `backup_restore:upload_restore`| Upload `.zip` and restore |
| `/backup-restore/schedule/` | `views.schedule_settings_view`| `backup_restore:schedule`| Automated retention & frequency |
| `/backup-restore/logs/` | `views.logs_view` | `backup_restore:logs` | Operation audit trail log |
