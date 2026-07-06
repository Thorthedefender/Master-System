@echo off
echo Master System v015-p1-s6 check
echo Using active-slice validation; full cumulative smoke audit is not run by this command.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0master_system_v015_p1_s6_check.ps1"
exit /b %ERRORLEVEL%
