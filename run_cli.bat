@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto :failed
)
".venv\Scripts\python.exe" -c "import docx, PIL, bs4, playwright" >nul 2>&1
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto :failed
)
".venv\Scripts\python.exe" main.py %*
set "writer_exit=%errorlevel%"
pause
exit /b %writer_exit%
:failed
echo Setup failed. Please install Python 3.11+ and retry.
pause
exit /b 1
