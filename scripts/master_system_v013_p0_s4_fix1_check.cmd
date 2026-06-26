@echo off
setlocal
echo Master System v013-p0-s4-fix1 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v013_p0_s4_fix1_check.ps1"
exit /b %ERRORLEVEL%
