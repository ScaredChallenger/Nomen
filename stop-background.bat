@echo off
REM Stop the background NOMEN server (ports 8123-8140) and clear its pid file.
setlocal
cd /d "%~dp0"

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ports = 8123..8140; $procs = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $ports -contains $_.LocalPort } | Select-Object -ExpandProperty OwningProcess -Unique; if (-not $procs) { Write-Host 'No running NOMEN server found on ports 8123-8140.'; exit 0 }; foreach ($p in $procs) { try { Stop-Process -Id $p -Force; Write-Host ('Stopped NOMEN (pid ' + $p + ').') } catch { } }"

if exist "data\nomen.pid" del "data\nomen.pid" >nul 2>nul
