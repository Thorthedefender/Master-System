
@echo off
setlocal
echo Master System v010-p7-s1-fix1 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v010_p7_s1_fix1_check.ps1"
exit /b %ERRORLEVEL%
