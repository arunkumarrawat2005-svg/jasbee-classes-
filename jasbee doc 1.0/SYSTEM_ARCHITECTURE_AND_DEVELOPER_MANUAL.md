# Jasbee Classes — System Architecture & Technical Manual (v1.0)

This document provides a comprehensive technical overview of the architecture, data modeling, business engines, security practices, and deployment design of the **Jasbee Classes Management System**.

---

## 1. Technology Stack & Environment

| Layer | Component | Specification |
| :--- | :--- | :--- |
| **Backend Framework** | Django | 6.0.7 (Python 3.11+ / 3.14 compatible) |
| **Database** | MySQL / PyMySQL | MySQL 8.0 / MariaDB with UTF8MB4 charset, strict SQL mode |
| **Test Database** | SQLite In-Memory | Automatic fallback for isolated unit testing |
| **WSGI Server** | Waitress | Multi-threaded Windows production server (8 worker threads) |
| **Static File Serving**| WhiteNoise | Compressed, manifest-hashed static caching |
| **Reporting / Export** | ReportLab & OpenPyXL| Dynamic PDF generation and Excel (.xlsx) data processing |
| **Image Processing** | Pillow (PIL) | Automated square thumbnail generation & avatar cropping |
| **Frontend UI** | Bootstrap 5 + Icons | Responsive HTML5, Bootstrap 5.3, Cropper.js |

---

## 2. Directory & Application Structure

```text
jasbee_classes/
├── jasbee_classes/            # Project configuration & settings
│   ├── settings.py           # Core settings, MySQL/SQLite test config, Whitenoise
│   ├── urls.py               # Main URL dispatcher
│   └── wsgi.py               # WSGI entrypoint
│
├── core/                     # Student lifecycle, fee cycles, payments, reminders, reports
│   ├── models.py             # Student, FeeCycle, Payment, DueAdjustment, Reminder models
│   ├── views.py              # Controllers & views for students, fees, balance sheet
│   ├── forms.py              # ModelForms with validation logic
│   ├── reminders.py          # Dynamic template interpolation & reminder processor
│   ├── reports.py            # PDF receipt generation and balance sheet summaries
│   ├── signals.py            # Post-save audit logging and automated cycle triggers
│   └── tests/                # Comprehensive unit and integration test suites
│
├── seating/                  # Library / hall visual grid layout & seat allocation
│   ├── models.py             # Seat (row, col coordinates), SeatAssignment
│   ├── views.py              # Visual seat map rendering, Excel import/export
│   └── tests/                # Seating assignment & collision test cases
│
├── attendance/               # Daily presence tracking & monthly percentage reports
│   ├── models.py             # AttendanceRecord (unique per student + date)
│   ├── views.py              # Daily marking, bulk actions, monthly analytical summaries
│   └── tests/                # Attendance calculation & export test cases
│
├── backup_restore/           # Enterprise backup engine, SHA-256 validator, restore manager
│   ├── models.py             # BackupRecord, RestoreRecord, OperationLog, BackupSchedule
│   ├── utils/
│   │   ├── backup_engine.py  # mysqldump + PyMySQL pure-Python fallback exporter
│   │   └── restore_engine.py # Safety snapshot, Zip-Slip sanitizer, MySQL restore executor
│   └── tests/                # Archive verification & security unit tests
│
├── media/                    # Student photos & generated assets
├── staticfiles/              # Collected static files for WhiteNoise serving
├── backups/                  # Local storage for generated .zip backup archives
├── logs/                     # System and server execution logs
├── run_waitress.py           # Multi-threaded WSGI server runner
├── start_jasbee_classes.bat  # Windows batch launcher with port conflict resolution
├── JasbeeClasses_Launcher.vbs# Silent desktop double-click launcher
└── setup_windows_scheduler.bat# Automated Windows Task Scheduler registrar
```

---

## 3. Core Business Engines

### A. Admission-Date-Based Fee Engine
1. **Anchor Date**: When a student is created with `joined_date`, `compute_cycle_dates(start_date, custom_days)` calculates:
   - Monthly cycle: `(start_date, start_date + 1 month - 1 day)`.
   - Custom cycle: `(start_date, start_date + custom_days - 1 day)`.
2. **Immutability Principle**:
   - `FeeCycle.fee_amount` stores the snapshot rate for that specific cycle.
   - Adjusting a student's `default_monthly_fee` only takes effect when generating future cycles.
3. **Smart Payment Auto-Allocation (FIFO)**:
   - When a payment is recorded without an explicit `fee_cycle` selected, `_record_and_allocate_payment` iterates through all unpaid cycles ordered by `cycle_start ASC` and settles the oldest balances first.
4. **Current vs. Previous Dues**:
   - `student.current_cycle_due()` computes outstanding balance on the most recent cycle.
   - `student.previous_outstanding_due()` sums outstanding balances on all older cycles.
5. **Audited Due Adjustments (`DueAdjustment`)**:
   - Stores fee waivers with required `reason`, `remarks`, `adjusted_by`, and `adjusted_at`.
   - Modifies `FeeCycle.due_amount()` (`fee_amount - paid_amount - adjusted_amount`) without faking payment receipts or distorting financial totals.

### B. Configurable Reminder Pipeline
1. **Rule Offsets (`ReminderRule`)**:
   - `BEFORE_DUE`: Triggers $N$ days prior to `cycle_end`.
   - `ON_DUE_DATE`: Triggers on `cycle_end` ($N = 0$).
   - `AFTER_DUE`: Triggers $N$ days after `cycle_end` (overdue).
2. **Template Placeholder Substitution**:
   - Supports `{{student_name}}`, `{{fee_amount}}`, `{{paid_amount}}`, `{{due_amount}}`, `{{due_date}}`, `{{cycle_start}}`, `{{cycle_end}}`, and `{{institute_name}}`.
3. **Deduplication & Stop Condition**:
   - Checks `ReminderHistory` for existing `(fee_cycle, rule, status='SENT')` to prevent multiple messages for the same cycle event.
   - Automatically skips reminder dispatch if `cycle.due_amount() <= 0`.
   - Missing email records are logged with `status='SKIPPED'` without failing execution.

### C. Backup & Restore Architecture
1. **Self-Contained Archive Package**:
   - `database.sql`: Clean MySQL dump with foreign key checks toggled.
   - `media/`: Complete directory of student photos and media attachments.
   - `backup_manifest.json`: Metadata, timestamp, record counts, and engine version.
   - `system_info.json`: System platform, Django version, and hash metadata.
2. **Dual Dump Mechanism**:
   - Primary: Fast native `mysqldump` subprocess with credentials passed securely via environment variable (`MYSQL_PWD`).
   - Secondary: Pure-Python PyMySQL streaming cursor fallback if `mysqldump.exe` is not installed on PATH.
3. **Security Posture**:
   - **Zip-Slip Protection**: `validate_archive_paths` verifies that every archive member resolves strictly within the target extraction directory.
   - **SHA-256 Checksum**: Calculated and stored on `BackupRecord.checksum_sha256` and validated prior to restoration.
   - **Safety Snapshot (`PRE_RESTORE`)**: Automatically creates a pre-restore backup before modifying the live database, with rollback on error.
   - **Concurrency Control**: Thread-safe execution using `_BACKUP_LOCK = threading.Lock()`.

---

## 4. Seating & Attendance Modules

### Seating
- **Grid Layout**: `Seat` models have integer coordinates (`row`, `col`) and `seat_number`.
- **One-to-One Integrity**: `SeatAssignment` has a `OneToOneField` to `Seat` and `Student`. Reassigning a student to a different seat automatically releases their previous assignment.
- **Excel Plan IO**: `openpyxl` exports and imports hall layouts while retaining active student assignments.

### Attendance
- **Unique Constraint**: `AttendanceRecord` enforces `unique_together = [("student", "date")]`.
- **Status Values**: `PRESENT` and `ABSENT`.
- **Reporting Engine**: Calculates presence percentages, active student days, and generates multi-format reports (CSV, Excel, PDF).

---

## 5. Production WSGI & Windows Desktop Launch Design

```mermaid
graph TD
    A["Double-Click Desktop Shortcut<br/>(JasbeeClasses_Launcher.vbs)"] --> B["VBScript Script Host<br/>(WScript.Shell)"]
    B --> C["Port 8000 Cleanup<br/>(Terminates Stale Zombie PIDs)"]
    C --> D["Database Migrations<br/>(python manage.py migrate)"]
    D --> E["Waitress WSGI Server<br/>(run_waitress.py on 127.0.0.1:8000)"]
    E --> F["Readiness Polling<br/>(2.5s Sleep)"]
    F --> G["Default Web Browser<br/>(Opens http://127.0.0.1:8000/)"]
```

- **Waitress Configuration**: 8 worker threads, quiet mode configured, multi-threaded request processing.
- **Silent Launch**: `JasbeeClasses_Launcher.vbs` spawns `pythonw.exe` / `python.exe` with window mode `0` (hidden), preventing terminal windows from popping up or remaining on the screen.
