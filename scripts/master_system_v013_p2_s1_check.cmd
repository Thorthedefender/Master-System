@echo off
setlocal
cd /d "%~dp0.."
echo Master System v013-p2-s1 check
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v013_p2_s1_check.ps1"
exit /b %ERRORLEVEL%
