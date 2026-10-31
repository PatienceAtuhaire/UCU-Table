@echo off
REM UCU Table launcher for Windows. It always starts THIS folder's code.
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
set "APP_PORT=5050"
set "APP_VERSION=not a Git checkout"

REM Show which saved Git version is about to run, when Git is available.
where git >nul 2>&1
if not errorlevel 1 (
    for /f %%V in ('git rev-parse --short HEAD 2^>nul') do set "APP_VERSION=%%V"
)

REM Stop the existing listener so an older local app cannot remain on this port.
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /R /C:":%APP_PORT% .*LISTENING"') do (
    echo Stopping the previous app on port %APP_PORT% ^(process %%P^) ...
    taskkill /PID %%P /F >nul 2>&1
)

timeout /t 1 /nobreak >nul
set "PORT=%APP_PORT%"

echo.
echo ============================================================
echo  UCU Table is starting from:
echo  %CD%
echo  Git version: %APP_VERSION%
echo  Open: http://127.0.0.1:%APP_PORT%
echo  Leave this window open while using the app.
echo ============================================================
echo.

REM A new computer gets an isolated Python environment on its first launch.
if not exist ".venv\Scripts\python.exe" (
    echo Creating the project environment. This happens only once...
    python -m venv .venv
    if errorlevel 1 (
        echo Python 3.10 or later is required. Install it, then run this file again.
        pause
        exit /b 1
    )
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo Requirements could not be installed. Check the Internet connection and try again.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" webapp.py
