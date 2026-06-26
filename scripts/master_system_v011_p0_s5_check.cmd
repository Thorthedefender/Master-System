@echo off
setlocal
echo Master System v011-p0-s5 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v011_p0_s5_check.ps1"
exit /b %ERRORLEVEL%
