@echo off
setlocal
cd /d "%~dp0.."
echo Master System v013-p1-s12 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v013_p1_s12_check.ps1"
exit /b %ERRORLEVEL%
