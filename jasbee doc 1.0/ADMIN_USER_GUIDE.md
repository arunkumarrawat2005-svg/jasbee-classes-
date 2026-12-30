# Jasbee Classes — Administrator User Guide (v1.0)

Welcome to the **Jasbee Classes Management System**. This user guide is prepared specifically for institute administrators and owners to manage students, fee cycles, seat allocations, daily attendance, reports, and data backups without technical knowledge.

---

## Table of Contents
1. [Starting and Logging In](#1-starting-and-logging-in)
2. [Dashboard Overview](#2-dashboard-overview)
3. [Student Management](#3-student-management)
4. [Admission-Anchored Fee Cycles & Payment Collection](#4-admission-anchored-fee-cycles--payment-collection)
5. [Fee Waivers & Adjustments](#5-fee-waivers--adjustments)
6. [Interactive Seating Map](#6-interactive-seating-map)
7. [Attendance Tracking](#7-attendance-tracking)
8. [Automated Email Reminders](#8-automated-email-reminders)
9. [Financial Reports & Balance Sheet](#9-financial-reports--balance-sheet)
10. [Data Backup & Pendrive Safekeeping](#10-data-backup--pendrive-safekeeping)
11. [Troubleshooting & FAQs](#11-troubleshooting--faqs)

---

## 1. Starting and Logging In

1. **Start the Application**: Double-click the **Jasbee Classes** shortcut icon on your Windows Desktop.
2. **Browser Launch**: Your default web browser will automatically open to `http://127.0.0.1:8000/`.
3. **Log In**:
   - Enter your Administrator **Username** and **Password**.
   - Click **Log In**.
4. **Closing**: When finished for the day, simply close your browser tab. All data is automatically saved.

---

## 2. Dashboard Overview

The dashboard gives an immediate summary of your institute:
- **Active Students**: Total currently enrolled active students.
- **Occupied / Available Seats**: Real-time study-library seat occupancy.
- **Today's Attendance**: Number of students present vs. absent today.
- **Financial Balances**:
  - **Previous Outstanding Dues**: Sum of unpaid fees from past billing months.
  - **Current Cycle Dues**: Unpaid fees for the active billing cycle.
  - **Total Monthly Collections**: Amount collected during the current calendar month.

---

## 3. Student Management

### Adding a New Student
1. Click **Students &rarr; Add Student** in the navigation menu.
2. Fill in the student's details:
   - **Full Name** & **Mobile Number** (Required).
   - **Father's Name** & **Father's Mobile Number**.
   - **Date of Birth** & **Address**.
   - **Email Address** (Optional — used for automatic payment reminder emails).
   - **Admission Date** (Defaults to today, or choose when the student joined).
   - **Monthly Fee (₹)**: Default recurring fee amount (e.g., ₹1500.00).
   - **Custom Cycle Length (Optional)**: Leave empty for normal 1-month cycles, or enter custom days (e.g. `90` for quarterly billing).
   - **Student Photo**: Upload a passport photo. The built-in cropper allows zooming and centering.
3. Click **Save Student**.
   - A unique **Student ID** (e.g., `JC-2026-0001`) is automatically generated.
   - The student's **first fee billing cycle** is created automatically starting from their admission date.

### Searching and Filtering
- Search instantly by **Name**, **Student ID**, or **Phone Number**.
- Filter by status: **All Students**, **Active Only**, **Fees Due**, **Fully Paid**, or **Deactivated**.

---

## 4. Admission-Anchored Fee Cycles & Payment Collection

### How Fee Cycles Work
Unlike traditional systems that force everyone to the 1st of the calendar month, Jasbee Classes anchors fee cycles to **each student's admission date**:
- **Example**: If Rahul joins on **August 15**, his cycle is **15 Aug &rarr; 14 Sep**.
- His next cycle will be **15 Sep &rarr; 14 Oct**, and so on.
- **Fee Immutability**: If Rahul's monthly fee increases next year, past cycles remain untouched with their original historical rates.

### Collecting Fee Payments
1. Open the student's profile and click **Collect Payment** (or go to **Fees &rarr; Record Payment**).
2. Enter the details:
   - **Amount Paid (₹)**: Accepts full payment or partial installments (e.g., ₹1000 now, ₹500 later).
   - **Payment Method**: Cash, Online (UPI/GPay/PhonePe), Bank Transfer, or Cheque.
   - **Payment Date**: Date payment was received.
   - **Reference Note / Transaction ID**: Optional receipt or UPI note.
   - **Target Cycle**: Select a specific billing period, or leave on **Auto-allocate** to let the system automatically settle the oldest outstanding due first.
3. Click **Record Payment**.
4. **Print / Download Receipt**: Click **View Receipt** or **Download PDF** to print or share a formal payment receipt with the student.

---

## 5. Fee Waivers & Adjustments

If a student is granted a discount, scholarship, or special waiver:
1. Open the student's profile and click **Waive Dues**.
2. Enter the **Waiver Amount (₹)** and the **Mandatory Reason** (e.g., *"Merit scholarship 50% discount"* or *"Director approved waiver"*).
3. Click **Confirm Waiver**.
4. **Audit Safety**: The waiver reduces the outstanding due balance without faking payments or tampering with cash accounting records. All waivers are permanently logged under **Fees &rarr; Waiver History**.

---

## 6. Interactive Seating Map

1. Click **Seating &rarr; Visual Map**.
2. **Visual Legend**:
   - 🟢 **Green**: Empty seat available for assignment.
   - 🔴 **Red**: Occupied seat (displays student's name, photo thumbnail, and batch).
3. **Assigning a Seat**:
   - Click any green seat.
   - Select the student from the dropdown list.
   - Choose their **Course** (e.g. UPSC, SSC, Banking) and **Shift/Batch** (Morning, Evening, Full Day).
   - Click **Assign Seat**.
4. **Automatic Reassignment**: Assigning a student to a new seat automatically frees up their old seat with zero double-booking errors.
5. **Excel Layout**: You can export the seat plan to Excel or import a new hall layout anytime.

---

## 7. Attendance Tracking

1. Click **Attendance &rarr; Mark Attendance**.
2. Select today's date.
3. **Quick Bulk Marking**:
   - Click **Mark All Present** to set everyone to Present with one click.
   - Simply toggle any absent students to **Absent**.
4. Click **Save Attendance**.
5. **Monthly Reports**: Open **Attendance &rarr; Monthly Report** to view monthly attendance percentages (%) and filter by student or course.

---

## 8. Automated Email Reminders

The system automatically handles fee reminder emails:
- **Reminder Rules**: Sends friendly reminders before the due date (e.g. 3 days before), on the due date, and after the due date.
- **Auto-Stop Condition**: As soon as a student's balance reaches ₹0, reminders stop automatically.
- **Students Without Email**: Gracefully skipped without errors.
- **Manual Trigger**: Go to **Reminders &rarr; Reminder Log** and click **Send Reminders Now** to process immediately.

---

## 9. Financial Reports & Balance Sheet

- **Reports Hub**: Access comprehensive reports at **Reports &rarr; Reports Center**.
- **Balance Sheet**: View total collections, outstanding dues, waived amounts, and payment breakdown across any custom date range.
- **One-Click Export**: Export reports directly to **Excel (.xlsx)** or **PDF**.

---

## 10. Data Backup & Pendrive Safekeeping

All student records, photos, payments, and attendance are stored safely on your computer.

### Taking a Manual Backup
1. Go to **Backup & Restore** in the navigation bar.
2. Click **Create Backup Now**.
3. A compressed `.zip` backup package containing the complete database, student photos, and verification manifest will be generated.
4. Click **Download Backup** to save a copy onto your USB Pendrive or external hard drive.

### Restoring a Backup
1. Go to **Backup & Restore &rarr; Restore Backup**.
2. Select an existing backup from your history, or click **Upload Backup Archive** to restore from a pendrive `.zip` file.
3. Click **Proceed to Restore**.
4. The system automatically creates a safety snapshot before applying the restore.

---

## 11. Troubleshooting & FAQs

- **Q: My browser says "This site can't be reached" when I open the app.**
  - **A**: Double-click the **Jasbee Classes** desktop shortcut again and wait 3 seconds. The system will start and open your browser automatically.
- **Q: A student paid half the fee today and half next week. How do I record this?**
  - **A**: Record a payment for the partial amount today (e.g. ₹1000). The cycle status will show ₹500 remaining due. When the student pays next week, record another payment of ₹500. The cycle will automatically mark as Fully Paid.
- **Q: Can I access the system without internet?**
  - **A**: Yes! Jasbee Classes runs 100% locally on your computer. You only need internet connectivity if you wish to send outgoing email reminders.
