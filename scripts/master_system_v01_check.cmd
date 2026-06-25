@echo off
setlocal
echo Master System v0.1 foundation check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v01_check.ps1"
exit /b %ERRORLEVEL%
