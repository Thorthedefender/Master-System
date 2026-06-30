@echo off
setlocal
echo Master System v013-p0-s10 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v013_p0_s10_check.ps1"
exit /b %ERRORLEVEL%
