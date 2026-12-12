@echo off
setlocal EnableExtensions
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\monitor_only.ps1" %*
exit /b %errorlevel%
