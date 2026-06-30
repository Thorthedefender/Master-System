@echo off
echo Master System v013-p0-s11 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v013_p0_s11_check.ps1"
exit /b %ERRORLEVEL%
