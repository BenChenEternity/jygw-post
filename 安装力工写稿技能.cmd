@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run run.bat once to prepare the local environment.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -I -B -X utf8 web\install_workbuddy.py
pause
