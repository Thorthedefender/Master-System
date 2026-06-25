@echo off
setlocal
echo Master System smoke check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_smoke_check.ps1"
exit /b %ERRORLEVEL%
