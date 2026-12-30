@echo off
setlocal enabledelayedexpansion
title Jasbee Classes Management System

echo ===================================================
echo     JASBEE CLASSES MANAGEMENT SYSTEM
echo ===================================================
echo Starting application...
echo.

cd /d "%~dp0"

:: 1. If .venv is not present, run setup automatically
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo Performing one-time initialization...
    call "%~dp0setup_new_machine.bat"
)

:: 2. Find Python executable (.venv, venv, or PATH)
set "PYTHON_EXE="
set "PYTHONW_EXE="
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
    set "PYTHONW_EXE=%~dp0.venv\Scripts\pythonw.exe"
) else if exist "%~dp0venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0venv\Scripts\python.exe"
    set "PYTHONW_EXE=%~dp0venv\Scripts\pythonw.exe"
) else (
    for /f "delims=" %%I in ('where python.exe 2^>nul') do (
        if not defined PYTHON_EXE set "PYTHON_EXE=%%I"
    )
    for /f "delims=" %%I in ('where pythonw.exe 2^>nul') do (
        if not defined PYTHONW_EXE set "PYTHONW_EXE=%%I"
    )
)

if not defined PYTHON_EXE (
    echo [ERROR] Python was not found on your system or in a virtual environment.
    echo Please run setup_new_machine.bat to configure Python.
    pause
    exit /b 1
)

:: 3. Ensure required application folders exist
if not exist "%~dp0backups" mkdir "%~dp0backups"
if not exist "%~dp0media" mkdir "%~dp0media"
if not exist "%~dp0logs" mkdir "%~dp0logs"
if not exist "%~dp0exports" mkdir "%~dp0exports"

:: 4. Free port 8000 if occupied by a previous zombie process
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000 ^| findstr LISTENING') do (
    taskkill /F /PID %%a > nul 2>&1
)

:: 5. Launch server in the background and open browser
echo Starting web server on http://127.0.0.1:8000 ...
if defined PYTHONW_EXE (
    start "" "%PYTHONW_EXE%" "%~dp0run_waitress.py"
) else (
    start "Jasbee Classes Server" /min "%PYTHON_EXE%" "%~dp0run_waitress.py"
)

:: 6. Wait for server readiness and open default browser
echo Waiting for server to initialize...
ping -n 4 127.0.0.1 > nul
start http://127.0.0.1:8000/

echo.
echo ===================================================
echo [SUCCESS] Jasbee Classes is running at:
echo http://127.0.0.1:8000/
echo ===================================================
echo.
ping -n 3 127.0.0.1 > nul
exit /b 0
