@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v014_p1_s3_check.ps1"
exit /b %ERRORLEVEL%
