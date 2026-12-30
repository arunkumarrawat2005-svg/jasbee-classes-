@echo off
setlocal enabledelayedexpansion
title Jasbee Classes - Windows Task Scheduler Setup

echo ===================================================
echo   JASBEE CLASSES - AUTOMATED TASKS CONFIGURATION
echo ===================================================
echo.
echo This script will register automated background tasks in Windows Task Scheduler:
echo   1. Hourly Backup Scheduler (runs python manage.py run_scheduled_backups)
echo   2. Daily Reminder Processor (runs python manage.py process_reminders daily at 09:00 AM)
echo.

cd /d "%~dp0"

:: Find Python executable
set "PYTHON_EXE="
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
) else if exist "%~dp0venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0venv\Scripts\python.exe"
) else (
    for %%P in (python.exe) do (
        set "PYTHON_EXE=%%~$PATH:P"
    )
)

if "%PYTHON_EXE%"=="" (
    echo [ERROR] Python was not found. Please install Python or set up a virtual environment.
    pause
    exit /b 1
)

set "MANAGE_PY=%~dp0manage.py"

echo Configuring Hourly Backup Task...
schtasks /create /tn "JasbeeClasses_BackupScheduler" /tr "\"%PYTHON_EXE%\" \"%MANAGE_PY%\" run_scheduled_backups" /sc HOURLY /mo 1 /f
if %errorlevel% equ 0 (
    echo [SUCCESS] Backup scheduler task registered successfully.
) else (
    echo [WARNING] Could not register backup scheduler task. (Try running as Administrator)
)

echo.
echo Configuring Daily Reminder Task (09:00 AM)...
schtasks /create /tn "JasbeeClasses_ReminderScheduler" /tr "\"%PYTHON_EXE%\" \"%MANAGE_PY%\" process_reminders" /sc DAILY /st 09:00 /f
if %errorlevel% equ 0 (
    echo [SUCCESS] Reminder scheduler task registered successfully.
) else (
    echo [WARNING] Could not register reminder scheduler task. (Try running as Administrator)
)

echo.
echo ===================================================
echo Setup complete!
echo ===================================================
pause
