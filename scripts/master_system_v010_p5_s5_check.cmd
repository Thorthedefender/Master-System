@echo off
setlocal
echo Master System v010-p5-s5 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v010_p5_s5_check.ps1"
exit /b %ERRORLEVEL%
