@echo off
REM Rebuild both release artifacts (folder zip + standalone) with the NOMEN icon.
REM Stops any running instance first: a running exe locks dist\*.exe and PyInstaller
REM then dies with "PermissionError: Access is denied" when it tries to replace it.
setlocal
cd /d "%~dp0"

if not exist "dist" mkdir dist
if not exist "fingerprint\web\static\favicon.ico" (
    echo Missing icon: fingerprint\web\static\favicon.ico
    exit /b 1
)

echo [1/4] Stopping running instances ...
if exist "dist\Nomen\Nomen.exe"     "dist\Nomen\Nomen.exe" --stop        >nul 2>&1
if exist "dist\Nomen-standalone.exe" "dist\Nomen-standalone.exe" --stop  >nul 2>&1
taskkill /IM Nomen.exe /F >nul 2>&1
taskkill /IM Nomen-standalone.exe /F >nul 2>&1
ping -n 3 127.0.0.1 >nul

echo [2/4] Removing stale binaries ...
if exist "dist\Nomen-standalone.exe" del /f /q "dist\Nomen-standalone.exe"
if exist "dist\Nomen-windows-x64.zip" del /f /q "dist\Nomen-windows-x64.zip"
if exist "dist\Nomen" rmdir /s /q "dist\Nomen"
ping -n 2 127.0.0.1 >nul

set COMMON=--noconfirm --noconsole --icon "fingerprint\web\static\favicon.ico" --add-data "fingerprint\web\templates;fingerprint\web\templates" --add-data "fingerprint\web\static;fingerprint\web\static" --collect-submodules uvicorn --collect-submodules sse_starlette --collect-submodules fingerprint

echo [3/4] Building folder launcher ...
py -3.12 -m PyInstaller %COMMON% --onedir --name Nomen nomen_serve.pyw || goto :fail
echo [3/4] Building standalone launcher ...
py -3.12 -m PyInstaller %COMMON% --onefile --name Nomen-standalone nomen_serve.pyw || goto :fail

echo [4/4] Zipping ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path 'dist\Nomen\*' -DestinationPath 'dist\Nomen-windows-x64.zip' -Force" || goto :fail

echo.
echo Done:
dir /b dist
exit /b 0

:fail
echo Build failed. If it mentions PermissionError, stop the running exe and retry.
exit /b 1
