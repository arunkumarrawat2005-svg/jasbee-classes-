# Jasbee Classes — Installation & Deployment Guide (v1.0)

This guide provides end-to-end instructions for deploying the **Jasbee Classes Management System** onto a target Windows PC (Windows 10 or Windows 11).

---

## 1. System Requirements

- **Operating System**: Windows 10 or Windows 11 (64-bit).
- **Python**: Version 3.11, 3.12, 3.13, or 3.14 (with "Add Python to PATH" selected).
- **Database**: MySQL Server 8.0+, MariaDB 10.6+, or XAMPP (MySQL).
- **Memory (RAM)**: Minimum 4 GB (8 GB recommended).
- **Disk Space**: 500 MB for application + space for student photos and backups.

---

## 2. Step-by-Step Installation

### Step A: Install Python (If not already installed)
1. Download Python from [https://www.python.org/downloads/](https://www.python.org/downloads/).
2. Run the installer and **IMPORTANT**: Check the box:
   > ☑ **Add python.exe to PATH**
3. Complete the installation.

---

### Step B: Set Up MySQL Database
1. Open your MySQL Command Line Client or phpMyAdmin and run the following SQL commands:

```sql
-- 1. Create database with UTF8MB4 support
CREATE DATABASE IF NOT EXISTS jasbee_classes CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- 2. Create user and grant privileges (REPLACE placeholder with a strong unique password)
CREATE USER IF NOT EXISTS 'jasbee_user'@'localhost' IDENTIFIED BY '<STRONG_UNIQUE_DB_PASSWORD>';
GRANT ALL PRIVILEGES ON jasbee_classes.* TO 'jasbee_user'@'localhost';
FLUSH PRIVILEGES;
```

---

### Step C: Configure the Application Settings (`.env`)
1. In the `jasbee_classes` folder, copy `.env.example` to `.env` and open `.env` in Notepad.
2. Replace ALL placeholder values with strong, unique secrets:

```ini
# Security (generate key via: python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())")
DJANGO_SECRET_KEY=<GENERATE_WITH_get_random_secret_key()>
DEBUG=False
ALLOWED_HOSTS=127.0.0.1,localhost

# Database Configuration (use DB_ENGINE=sqlite3 only for standalone single-PC desktop setups)
DB_ENGINE=mysql
ALLOW_SQLITE_FALLBACK=False
DB_NAME=jasbee_classes
DB_USER=jasbee_user
DB_PASSWORD=<STRONG_UNIQUE_DB_PASSWORD>
DB_HOST=127.0.0.1
DB_PORT=3306

# Optional Backup Encryption (generate via Fernet.generate_key())
BACKUP_ENCRYPTION_KEY=

# Institute & Email Settings
TIME_ZONE=Asia/Kolkata
```

---

### Step D: One-Click Automated Setup
In the `jasbee_classes` folder, double-click:
👉 **`setup_new_machine.bat`**

This script will automatically:
1. Detect Python.
2. Create an isolated `.venv` environment.
3. Install all required dependencies (`requirements.txt`).
4. Run database migrations.
5. Compile and cache static web assets (`collectstatic`).
6. Place a **"Jasbee Classes"** shortcut icon directly on the user's Desktop.

---

### Step E: Create Administrator Account
To create your login credentials:
1. Open Command Prompt in the `jasbee_classes` directory.
2. Run:
   ```cmd
   python manage.py createsuperuser
   ```
3. Enter your desired **Username**, **Email**, and **Password**.

---

### Step F: Configure Windows Automated Schedulers (Optional)
To enable daily automatic fee reminders (09:00 AM) and hourly automated backups:
1. Right-click **`setup_windows_scheduler.bat`**.
2. Select **Run as administrator**.

---

## 3. Daily Launch & Operation

- **To Start**: Double-click the **Jasbee Classes** shortcut on the Desktop.
- **To Stop**: Simply close the web browser.

---

## 4. Troubleshooting & Maintenance

### Port 8000 Already in Use
If another application or previous zombie process is holding port 8000, `JasbeeClasses_Launcher.vbs` automatically terminates the conflict. Alternatively, you can change `JASBEE_PORT=8080` in `.env`.

### MySQL Connection Error
If you receive database connection errors:
1. Verify the MySQL service is running in Windows Services (`services.msc` &rarr; MySQL80 &rarr; Running).
2. Check that the username and password in `.env` match your MySQL database credentials.

### Moving to a New PC
1. Take a full backup via **Backup & Restore &rarr; Create Backup Now**.
2. Download the `.zip` archive to a pendrive.
3. On the new PC, complete Steps A through D, then use **Restore Backup &rarr; Upload Backup Archive** to restore the entire database and media library.
