@echo off
setlocal
echo Master System v014-p3-s7 check
echo Using active-slice validation; full cumulative smoke audit is not run by this command.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v014_p3_s7_check.ps1"
exit /b %ERRORLEVEL%
