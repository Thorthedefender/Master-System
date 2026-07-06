$ErrorActionPreference = "Stop"
Write-Host "Master System v014-p3-s6-fix1 check"
Write-Host "Fix target: PowerShell backtick escape in active-slice CheckText expectations"
Write-Host "Forward progress remains stopped; v014-p3-s7 is still locked."
& (Join-Path $PSScriptRoot "master_system_active_slice_check.ps1")
exit $LASTEXITCODE
