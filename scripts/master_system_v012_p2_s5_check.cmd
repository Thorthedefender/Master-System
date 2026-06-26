
@echo off
setlocal
echo Master System v012-p2-s5 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v012_p2_s5_check.ps1"
exit /b %ERRORLEVEL%
