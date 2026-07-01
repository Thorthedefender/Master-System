$ErrorActionPreference = "Stop"
Write-Host "Master System v015-p1-s10 check"
Write-Host "Using active-slice validation; full cumulative smoke audit is not run by this command."
& "$PSScriptRoot\master_system_active_slice_check.ps1"
