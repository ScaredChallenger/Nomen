@echo off
REM One-time setup: create a local virtualenv and install the dependencies.
setlocal
cd /d "%~dp0"
title NOMEN setup

where python >nul 2>nul
if errorlevel 1 (
    echo Python was not found on PATH. Install Python 3.11 or newer from https://python.org
    echo Make sure "Add python.exe to PATH" is ticked during installation.
    pause
    exit /b 1
)

REM Prefer the newest interpreter the py launcher offers (3.12 has the widest
REM wheel coverage); fall back to whatever `python` resolves to.
set PYBASE=python
py -3.12 --version >nul 2>nul && set PYBASE=py -3.12
echo Using: %PYBASE%
for /f "delims=" %%V in ('%PYBASE% --version') do echo %%V

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating .venv ...
    %PYBASE% -m venv .venv
    if errorlevel 1 (
        echo Could not create the virtual environment.
        pause
        exit /b 1
    )
) else (
    echo [1/3] .venv already exists.
)

echo [2/3] Updating pip ...
".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip

echo [3/3] Installing NOMEN dependencies ...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo Dependency installation failed. Scroll up for the reason.
    pause
    exit /b 1
)

echo.
echo Done. Start it with one of:
echo   run.bat                - dashboard with a console window
echo   start-background.bat   - no console, browser opens, runs in the background
echo   install-autostart.bat  - also launch it automatically at login
echo.
echo Optional, for Tier 2 JS platforms:
echo   .venv\Scripts\python.exe -m pip install playwright
echo   .venv\Scripts\python.exe -m playwright install chromium
echo.
pause
