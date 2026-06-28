@echo off
echo Master System v013-p1-s3 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v013_p1_s3_check.ps1"
exit /b %ERRORLEVEL%
