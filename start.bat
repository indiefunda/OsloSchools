@echo off
rem ============================================================
rem  OsloSchools - one-click updater (Windows)
rem  Creates the Python environment on first run, installs the
rem  dependencies, then opens the local web UI in your browser.
rem  Double-click this file to start (or pass --autorun / --local).
rem ============================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONUNBUFFERED=1

where python >nul 2>nul
if errorlevel 1 (
    echo.
    echo Python was not found. Install it from https://www.python.org/downloads/
    echo and make sure "Add Python to PATH" is checked during installation.
    echo.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo Failed to create the virtual environment.
        pause
        exit /b 1
    )
)

echo [2/3] Checking/installing dependencies...
".venv\Scripts\python.exe" -m pip install -q --upgrade pip >nul 2>nul
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
if errorlevel 1 (
    echo Failed to install dependencies. Check your internet connection.
    pause
    exit /b 1
)

echo [3/3] Starting the OsloSchools updater...
echo       Live progress will appear BOTH in your browser and in this window.
echo.
".venv\Scripts\python.exe" -u app.py %*

pause
