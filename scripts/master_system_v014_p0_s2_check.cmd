@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v014_p0_s2_check.ps1"
exit /b %ERRORLEVEL%
