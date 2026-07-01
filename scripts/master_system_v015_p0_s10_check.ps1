$ErrorActionPreference = "Stop"
Write-Host "Master System v015-p0-s10 check wrapper"
Write-Host "Mode: active-slice validation; full cumulative smoke audit is not run by this command."
& (Join-Path $PSScriptRoot "master_system_active_slice_check.ps1")
exit $LASTEXITCODE
