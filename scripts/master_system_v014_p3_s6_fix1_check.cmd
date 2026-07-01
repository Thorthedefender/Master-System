@echo off
setlocal
cd /d "%~dp0\.."
echo Master System v014-p3-s6-fix1 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v014_p3_s6_fix1_check.ps1"
exit /b %ERRORLEVEL%
