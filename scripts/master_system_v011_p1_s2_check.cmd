@echo off
setlocal
echo Master System v011-p1-s2 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v011_p1_s2_check.ps1"
exit /b %ERRORLEVEL%
