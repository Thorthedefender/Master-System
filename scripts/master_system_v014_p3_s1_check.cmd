@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v014_p3_s1_check.ps1"
exit /b %ERRORLEVEL%
