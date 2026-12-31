@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Please install the Python desktop dependencies first. See README.md.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -X utf8 launch.py
if errorlevel 1 pause
