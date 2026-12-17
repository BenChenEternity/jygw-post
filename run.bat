@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto :failed
)
set "PYEXE=.venv\Scripts\python.exe"
"%PYEXE%" -c "import docx, PIL, bs4, playwright, pypdf" >nul 2>&1
if errorlevel 1 (
    "%PYEXE%" -m pip install -r requirements.txt
    if errorlevel 1 goto :failed
)
if /i "%~1"=="--prepare-only" exit /b 0
if not defined JYGW_CODEX for /f "delims=" %%I in ('powershell.exe -NoProfile -NonInteractive -Command "(Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1).InstallLocation"') do if exist "%%I\app\resources\codex.exe" set "JYGW_CODEX=%%I\app\resources\codex.exe"
"%PYEXE%" -X utf8 -B web\server.py %*
if errorlevel 1 goto :failed
exit /b 0
:failed
echo Could not start the workbench. Check Python 3.11+ and the messages above.
pause
exit /b 1
