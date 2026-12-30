# Jasbee Classes — Database Schema & Data Dictionary (v1.0)

This document specifies the complete relational database schema, tables, data types, constraints, foreign keys, and indexes for the **Jasbee Classes Management System**.

---

## 1. Core Module Tables

### `core_student`
Stores the central student profile.

| Column | Data Type | Constraints / Details | Description |
| :--- | :--- | :--- | :--- |
| `id` | BIGINT | PRIMARY KEY, AUTO_INCREMENT | Internal row ID |
| `student_id` | VARCHAR(20) | UNIQUE, NOT NULL | Public ID (e.g. `JC-2026-0001`) |
| `name` | VARCHAR(100) | NOT NULL | Student's full name |
| `phone_number` | VARCHAR(15) | NOT NULL | Student's primary contact |
| `father_name` | VARCHAR(100) | NOT NULL | Father / Guardian name |
| `father_phone_number` | VARCHAR(15) | NULL, BLANK | Father contact |
| `date_of_birth` | DATE | NOT NULL | Date of birth |
| `address` | TEXT | NOT NULL | Residential address |
| `email` | VARCHAR(254) | NULL, BLANK, UNIQUE | Email address for reminders |
| `joined_date` | DATE | NOT NULL | Admission anchor date |
| `default_monthly_fee` | DECIMAL(10,2) | DEFAULT 0.00 | Default fee rate for new cycles |
| `custom_cycle_days` | INT UNSIGNED | NULL, BLANK | Custom cycle length in days |
| `is_active` | BOOLEAN | DEFAULT TRUE | Active enrollment toggle |
| `photo` | VARCHAR(100) | NULL, BLANK | Path to uploaded photo |
| `photo_thumbnail` | VARCHAR(100) | NULL, BLANK | Path to generated 120x120 thumbnail |
| `notes` | TEXT | BLANK | Administrative notes |
| `created_at` | DATETIME | NOT NULL | Creation timestamp |
| `updated_at` | DATETIME | NOT NULL | Last update timestamp |

**Indexes**:
- `student_id` (Unique)
- `email` (Unique where not null)
- `(is_active, name)`

---

### `core_feecycle`
Represents an immutable, admission-anchored billing period for a student.

| Column | Data Type | Constraints / Details | Description |
| :--- | :--- | :--- | :--- |
| `id` | BIGINT | PRIMARY KEY, AUTO_INCREMENT | Internal cycle ID |
| `student_id` | BIGINT | FK &rarr; `core_student.id` (CASCADE) | Student reference |
| `cycle_start` | DATE | NOT NULL | Start date of billing period |
| `cycle_end` | DATE | NOT NULL | Last day / due date of period |
| `fee_amount` | DECIMAL(10,2) | NOT NULL, DEFAULT 0.00 | Snapshot fee amount for period |
| `reminder_enabled` | BOOLEAN | DEFAULT TRUE | Silence reminders toggle |
| `is_deleted` | BOOLEAN | DEFAULT FALSE | Soft deletion toggle |
| `deleted_at` | DATETIME | NULL, BLANK | Soft deletion timestamp |
| `notes` | TEXT | BLANK | Period notes |
| `created_at` | DATETIME | NOT NULL | Record creation timestamp |
| `updated_at` | DATETIME | NOT NULL | Record update timestamp |

**Constraints & Indexes**:
- `UNIQUE(student_id, cycle_start)`
- `INDEX core_feecyc_student_b5b9f7_idx (student_id, is_deleted, -cycle_start)`
- `INDEX core_feecyc_cycle_s_1f7253_idx (cycle_start, cycle_end)`

---

### `core_payment`
Immutable financial transaction ledger.

| Column | Data Type | Constraints / Details | Description |
| :--- | :--- | :--- | :--- |
| `id` | BIGINT | PRIMARY KEY, AUTO_INCREMENT | Internal payment ID |
| `student_id` | BIGINT | FK &rarr; `core_student.id` (CASCADE) | Student reference |
| `fee_cycle_id` | BIGINT | FK &rarr; `core_feecycle.id` (SET NULL), NULL | Allocated fee cycle |
| `amount` | DECIMAL(10,2) | NOT NULL, MIN(0.01) | Amount collected (₹) |
| `method` | VARCHAR(10) | Choices: `CASH`, `ONLINE`, `CHEQUE`, `BANK` | Payment mode |
| `payment_date` | DATE | NOT NULL | Date payment received |
| `receipt_number` | VARCHAR(50) | NULL, BLANK | Formatted receipt ID (`REC-0001`) |
| `reference_note` | VARCHAR(255) | BLANK | Transaction / UPI ref note |
| `recorded_by_id` | INT | FK &rarr; `auth_user.id` (SET NULL), NULL | Staff user who recorded |
| `created_at` | DATETIME | NOT NULL | Timestamp |

**Indexes**:
- `INDEX core_paymen_payment_a103cb_idx (payment_date)`
- `INDEX core_paymen_student_9a034e_idx (student_id, payment_date)`

---

### `core_dueadjustment`
Audited fee waivers and administrative balance reductions.

| Column | Data Type | Constraints / Details | Description |
| :--- | :--- | :--- | :--- |
| `id` | BIGINT | PRIMARY KEY, AUTO_INCREMENT | Internal adjustment ID |
| `student_id` | BIGINT | FK &rarr; `core_student.id` (CASCADE) | Student reference |
| `fee_cycle_id` | BIGINT | FK &rarr; `core_feecycle.id` (SET NULL), NULL | Target fee cycle |
| `amount` | DECIMAL(10,2) | NOT NULL, MIN(0.01) | Waived amount (₹) |
| `reason` | TEXT | NOT NULL | Required audit justification |
| `remarks` | VARCHAR(255) | BLANK | Optional notes |
| `adjusted_by_id` | INT | FK &rarr; `auth_user.id` (SET NULL), NULL | Authorizing user |
| `adjusted_at` | DATETIME | NOT NULL | Adjustment timestamp |

---

### `core_reminderrule` & `core_reminderhistory`
Reminder engine configuration and dispatch audit trail.

- `core_reminderrule`: `trigger_type` (`BEFORE_DUE`, `ON_DUE_DATE`, `AFTER_DUE`), `days_offset`, `message_template`, `is_enabled`, `channel`.
- `core_reminderhistory`: `student_id`, `fee_cycle_id`, `rule_id`, `status` (`SCHEDULED`, `SENT`, `FAILED`, `SKIPPED`), `recipient`, `amount_due_at_send`, `message_content`.

---

## 2. Seating Module Tables

### `seating_seat`
| Column | Data Type | Description |
| :--- | :--- | :--- |
| `id` | BIGINT (PK) | Internal seat ID |
| `seat_number` | INT UNSIGNED (UNIQUE) | Visual seat label (1, 2, 3, ...) |
| `row` | INT UNSIGNED | Grid row coordinate |
| `col` | INT UNSIGNED | Grid column coordinate |
| `is_active` | BOOLEAN (DEFAULT TRUE) | Enable / disable physical seat |

### `seating_seatassignment`
| Column | Data Type | Description |
| :--- | :--- | :--- |
| `id` | BIGINT (PK) | Internal assignment ID |
| `seat_id` | BIGINT (OneToOne, CASCADE) | Assigned seat |
| `student_id` | BIGINT (OneToOne, CASCADE) | Assigned student |
| `course` | VARCHAR(100) | Course title (e.g. UPSC, SSC) |
| `batch` | VARCHAR(100) | Shift / timing (e.g. Morning 8-12) |
| `assigned_at` | DATETIME | Timestamp when allocated |

---

## 3. Attendance Module Tables

### `attendance_attendancerecord`
| Column | Data Type | Description |
| :--- | :--- | :--- |
| `id` | BIGINT (PK) | Internal attendance ID |
| `student_id` | BIGINT (FK &rarr; `core_student.id`) | Student reference |
| `date` | DATE | Attendance date |
| `status` | VARCHAR(10) | `PRESENT` or `ABSENT` |
| `marked_at` | DATETIME | Last modified timestamp |
| `notes` | VARCHAR(255) | Optional remarks |

**Constraints**:
- `UNIQUE(student_id, date)`
- `INDEX attendance__date_1a2b3c_idx (date)`
- `INDEX attendance__student_4d5e6f_idx (student_id, date)`

---

## 4. Backup & Restore Module Tables

- **`backup_restore_backuprecord`**: `filename`, `file_path`, `file_size_bytes`, `checksum_sha256`, `backup_type` (`MANUAL`, `SCHEDULED`, `PRE_RESTORE`), `status` (`SUCCESS`, `FAILED`), `student_count`, `payment_count`.
- **`backup_restore_restorerecord`**: `source_backup_id`, `uploaded_filename`, `safety_backup_path`, `status` (`SUCCESS`, `FAILED`), `restored_by_id`, `restored_at`.
- **`backup_restore_backupschedule`**: `is_enabled`, `frequency` (`HOURLY`, `DAILY`, `WEEKLY`), `retention_count`.
