@echo off
REM Add NOMEN to the Windows Startup folder so it launches at login, invisibly.
setlocal
cd /d "%~dp0"

set TARGET=%~dp0start-background.bat
set STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup
set LNK=%STARTUP%\NOMEN.lnk

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%LNK%');" ^
  "$s.TargetPath='%TARGET%'; $s.WorkingDirectory='%~dp0';" ^
  "$s.WindowStyle=7; $s.Description='NOMEN identity dashboard'; $s.Save()"

if errorlevel 1 (
    echo Could not create the shortcut. Create it manually in:
    echo   %STARTUP%
    pause
    exit /b 1
)

echo Installed: NOMEN will start in the background at every login.
echo Shortcut: %LNK%
echo To undo, delete that shortcut.
pause
