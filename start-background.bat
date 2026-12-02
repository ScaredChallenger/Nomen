@echo off
REM Start NOMEN in the background: no console window, the browser opens by itself.
REM Stop it later with stop-background.bat.
setlocal
cd /d "%~dp0"

set PYW=pythonw
if exist ".venv\Scripts\pythonw.exe" set PYW=.venv\Scripts\pythonw.exe

start "" "%PYW%" "%~dp0nomen_serve.pyw" >nul 2>&1
echo NOMEN is starting in the background.
echo Your browser should open on http://127.0.0.1:8123
echo If it does not, an instance may already be running - just open that address.
