@echo off
setlocal
echo Master System v010-p3-s2 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v010_p3_s2_check.ps1"
exit /b %ERRORLEVEL%
