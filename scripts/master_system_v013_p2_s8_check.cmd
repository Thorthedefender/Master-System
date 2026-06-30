@echo off
echo Master System v013-p2-s8 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v013_p2_s8_check.ps1"
exit /b %ERRORLEVEL%
