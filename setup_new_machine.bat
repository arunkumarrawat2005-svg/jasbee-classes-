@echo off
setlocal enabledelayedexpansion
title Jasbee Classes - One-Time Machine Setup

echo ===================================================
echo     JASBEE CLASSES - ONE-TIME SYSTEM SETUP
echo ===================================================
echo Setting up Jasbee Classes on this computer...
echo.

cd /d "%~dp0"

:: 1. Find or verify Python
set "PYTHON_EXE="

if exist "%~dp0.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
) else if exist "%~dp0venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0venv\Scripts\python.exe"
)

if not defined PYTHON_EXE (
    for /f "delims=" %%I in ('where python.exe 2^>nul') do (
        if not defined PYTHON_EXE set "PYTHON_EXE=%%I"
    )
)

if not defined PYTHON_EXE (
    for /f "delims=" %%I in ('where py.exe 2^>nul') do (
        if not defined PYTHON_EXE set "PYTHON_EXE=%%I"
    )
)

if not defined PYTHON_EXE (
    if exist "%LocalAppData%\Programs\Python\Python313\python.exe" set "PYTHON_EXE=%LocalAppData%\Programs\Python\Python313\python.exe"
    if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PYTHON_EXE=%LocalAppData%\Programs\Python\Python312\python.exe"
    if exist "%LocalAppData%\Programs\Python\Python311\python.exe" set "PYTHON_EXE=%LocalAppData%\Programs\Python\Python311\python.exe"
    if exist "C:\Python314\python.exe" set "PYTHON_EXE=C:\Python314\python.exe"
    if exist "C:\Python313\python.exe" set "PYTHON_EXE=C:\Python313\python.exe"
    if exist "C:\Python312\python.exe" set "PYTHON_EXE=C:\Python312\python.exe"
    if exist "C:\Python311\python.exe" set "PYTHON_EXE=C:\Python311\python.exe"
)

if not defined PYTHON_EXE (
    echo.
    echo ===================================================
    echo [ACTION REQUIRED] Python is not installed on this PC.
    echo.
    echo 1. Download and install Python (Version 3.11, 3.12, 3.13, or 3.14):
    echo    https://www.python.org/downloads/
    echo.
    echo 2. IMPORTANT: During installation, CHECK the box:
    echo    "[X] Add python.exe to PATH"
    echo.
    echo 3. After installing Python, run this setup file again.
    echo ===================================================
    echo.
    pause
    exit /b 1
)

echo [1/6] Python found: %PYTHON_EXE%

:: 2. Create virtual environment if not present
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo [2/6] Creating isolated environment (.venv)...
    "%PYTHON_EXE%" -m venv "%~dp0.venv"
) else (
    echo [2/6] Isolated environment (.venv) already present.
)

set "VENV_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%VENV_PYTHON%" (
    set "VENV_PYTHON=%PYTHON_EXE%"
)

:: 3. Install / update required packages
echo [3/6] Installing required application components (Waitress, Django, Pillow, etc.)...
"%VENV_PYTHON%" -m pip install --upgrade pip
"%VENV_PYTHON%" -m pip install -r "%~dp0requirements.txt"

:: 4. Ensure environment configuration (.env)
if not exist "%~dp0.env" (
    if exist "%~dp0.env.example" (
        echo [4/6] Initializing default settings (.env)...
        copy "%~dp0.env.example" "%~dp0.env" > nul
    )
) else (
    echo [4/6] Settings file (.env) verified.
)

:: 5. Create storage folders & initialize system
echo [5/6] Preparing database, storage folders, and system records...
if not exist "%~dp0backups" mkdir "%~dp0backups"
if not exist "%~dp0media" mkdir "%~dp0media"
if not exist "%~dp0logs" mkdir "%~dp0logs"
if not exist "%~dp0exports" mkdir "%~dp0exports"

"%VENV_PYTHON%" "%~dp0manage.py" init_system
"%VENV_PYTHON%" "%~dp0manage.py" collectstatic --noinput > nul 2>&1

:: 6. Create Desktop Shortcut automatically
echo [6/6] Creating Desktop shortcut...
set "VBS_PATH=%~dp0JasbeeClasses_Launcher.vbs"
set "SHORTCUT_VBS=%temp%\create_shortcut_%random%.vbs"

echo Set oWS = WScript.CreateObject("WScript.Shell") > "%SHORTCUT_VBS%"
echo sLinkFile = oWS.SpecialFolders("Desktop") ^& "\Jasbee Classes.lnk" >> "%SHORTCUT_VBS%"
echo Set oLink = oWS.CreateShortcut(sLinkFile) >> "%SHORTCUT_VBS%"
echo oLink.TargetPath = "%VBS_PATH%" >> "%SHORTCUT_VBS%"
echo oLink.WorkingDirectory = "%~dp0" >> "%SHORTCUT_VBS%"
echo oLink.Description = "Jasbee Classes Management System" >> "%SHORTCUT_VBS%"
echo oLink.Save >> "%SHORTCUT_VBS%"

cscript //nologo "%SHORTCUT_VBS%"
del "%SHORTCUT_VBS%" > nul 2>&1

echo.
echo ===================================================
echo [SUCCESS] Jasbee Classes is fully configured!
echo.
echo Desktop Shortcut : "Jasbee Classes" (on Desktop)
echo Login URL        : http://127.0.0.1:8000/
echo.
echo IMPORTANT: If no admin account exists yet, run:
echo   "%VENV_PYTHON%" "%~dp0manage.py" createsuperuser
echo ===================================================
echo.
pause
