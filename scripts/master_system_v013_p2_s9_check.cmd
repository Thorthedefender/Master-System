@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v013_p2_s9_check.ps1"
exit /b %ERRORLEVEL%
