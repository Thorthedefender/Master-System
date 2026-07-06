$ErrorActionPreference = "Stop"

Write-Host "Master System v014-p3-s7 check"
Write-Host "Using active-slice validation; full cumulative smoke audit is not run by this command."
& (Join-Path $PSScriptRoot "master_system_active_slice_check.ps1")
exit $LASTEXITCODE
