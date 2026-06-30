@echo off
echo Master System v013-p1-s1-fix1 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v013_p1_s1_fix1_check.ps1"
exit /b %ERRORLEVEL%
