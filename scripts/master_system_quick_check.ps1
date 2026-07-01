$ErrorActionPreference = "Stop"
Write-Host "Master System quick current-slice check"
$Active = Join-Path $PSScriptRoot "master_system_active_slice_check.ps1"
if (-not (Test-Path $Active)) {
  Write-Host "FAIL: active-slice checker missing"
  Write-Host ""
  Write-Host "RESULT: FAIL (1 issue(s))"
  exit 1
}
& powershell -NoProfile -ExecutionPolicy Bypass -File $Active
exit $LASTEXITCODE
