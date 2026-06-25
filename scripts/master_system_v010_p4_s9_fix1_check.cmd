@echo off
setlocal
echo Master System v010-p4-s9-fix1 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v010_p4_s9_fix1_check.ps1"
exit /b %ERRORLEVEL%
