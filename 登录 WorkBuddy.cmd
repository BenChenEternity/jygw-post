@echo off
setlocal
cd /d "%~dp0"
title WorkBuddy - Tencent CLI Login
if not exist ".venv\Scripts\python.exe" (
    echo Run run.bat once to prepare the local environment.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -I -B -X utf8 web\login_workbuddy.py
if errorlevel 1 pause
