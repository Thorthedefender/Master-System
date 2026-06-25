@echo off
setlocal
set SCRIPT_DIR=%~dp0
powershell -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%master_system_v010_p0_s1_check.ps1"
exit /b %ERRORLEVEL%
