@echo off
title NOMEN — Identity Intelligence
cd /d "%~dp0"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
"%PY%" -c "import fastapi" >nul 2>nul
if errorlevel 1 (
    echo Dependencies are missing. Run install.bat first.
    pause
    exit /b 1
)
echo Starting NOMEN dashboard on http://127.0.0.1:8123  (Ctrl+C to stop)
"%PY%" -m fingerprint.web.app --host 127.0.0.1 --port 8123
