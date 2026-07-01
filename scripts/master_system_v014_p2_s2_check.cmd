@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v014_p2_s2_check.ps1"
exit /b %ERRORLEVEL%
