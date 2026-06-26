@echo off
setlocal
echo Master System v012-p1-s4 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v012_p1_s4_check.ps1"
exit /b %ERRORLEVEL%
