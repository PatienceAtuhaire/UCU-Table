@echo off
REM Start UCU Table on http://127.0.0.1:5050
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" webapp.py
) else (
    python webapp.py
)
