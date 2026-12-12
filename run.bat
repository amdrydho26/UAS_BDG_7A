@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if /i "%~1"=="stop" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\stop_all.ps1"
  exit /b %errorlevel%
)

if /i "%~1"=="monitor" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\monitor_only.ps1" %2 %3 %4 %5
  exit /b %errorlevel%
)

if /i "%~1"=="dev" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\run_all.ps1" -Dev
  exit /b %errorlevel%
)

powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\run_all.ps1" %*
exit /b %errorlevel%
