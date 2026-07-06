@echo off
setlocal
echo Master System v015-p0-s5 check
echo Using active-slice validation; full cumulative smoke audit is not run by this command.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v015_p0_s5_check.ps1"
exit /b %ERRORLEVEL%
