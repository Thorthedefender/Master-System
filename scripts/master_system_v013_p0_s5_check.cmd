@echo off
setlocal
echo Master System v013-p0-s5 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v013_p0_s5_check.ps1"
exit /b %ERRORLEVEL%
