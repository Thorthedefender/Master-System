@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v013_p3_s4_check.ps1"
exit /b %ERRORLEVEL%
