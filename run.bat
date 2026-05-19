@echo off
title ForgeOS - AI Distro Builder Startup
echo ===================================================
echo   ForgeOS - Automatic AI Distro Builder Bootstrapper
echo ===================================================

cd /d "%~dp0"

:: Check if Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not added to your PATH.
    echo Please install Python 3.10+ and try again.
    pause
    exit /b 1
)

:: Create virtual environment if it doesn't exist
if not exist ".venv" (
    echo [INFO] Creating Python virtual environment (.venv)...
    python -m venv .venv
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
)

:: Activate virtual environment
echo [INFO] Activating virtual environment...
call .venv\Scripts\activate.bat

:: Install requirements
echo [INFO] Installing/Updating dependencies...
pip install -r backend\requirements.txt
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)

:: Start the application and open browser
echo [INFO] Starting FastAPI server on http://localhost:8000...
echo [INFO] Opening your web browser...
start http://localhost:8000

python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
pause
