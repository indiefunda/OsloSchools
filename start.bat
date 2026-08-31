@echo off
rem ============================================================
rem  OsloSchools - one-click updater (Windows)
rem  Creates the Python environment on first run, installs the
rem  dependencies, then opens the local web UI in your browser.
rem  Double-click this file to start.
rem ============================================================
setlocal
cd /d "%~dp0"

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

echo [2/3] Installing dependencies (first run only)...
".venv\Scripts\python.exe" -m pip install -q --upgrade pip >nul 2>nul
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
if errorlevel 1 (
    echo Failed to install dependencies. Check your internet connection.
    pause
    exit /b 1
)

echo [3/3] Starting the updater...
echo.
echo The web page will open in your browser:
echo     http://127.0.0.1:8765
echo.
echo Keep this window open while the update runs.
echo Close it (or press Ctrl+C) to stop the updater.
echo.
".venv\Scripts\python.exe" app.py

pause
