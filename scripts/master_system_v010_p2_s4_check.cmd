@echo off
setlocal
echo Master System v010-p2-s4 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v010_p2_s4_check.ps1"
exit /b %ERRORLEVEL%
