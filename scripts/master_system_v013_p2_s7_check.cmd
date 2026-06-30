@echo off
echo Master System v013-p2-s7 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v013_p2_s7_check.ps1"
exit /b %ERRORLEVEL%
