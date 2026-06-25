@echo off
setlocal
echo Master System v010-p3-s6 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v010_p3_s6_check.ps1"
exit /b %ERRORLEVEL%
