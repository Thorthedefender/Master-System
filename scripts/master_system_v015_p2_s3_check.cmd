@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v015_p2_s3_check.ps1"
exit /b %ERRORLEVEL%
