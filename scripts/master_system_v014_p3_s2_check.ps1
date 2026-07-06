$ErrorActionPreference = "Stop"
Write-Host "Master System v014-p3-s2 check"
Write-Host "Using active-slice validation; full cumulative smoke audit is not run by this command."
$Active = Join-Path $PSScriptRoot "master_system_active_slice_check.ps1"
if (-not (Test-Path $Active)) {
  Write-Host "FAIL: active-slice checker missing"
  Write-Host ""
  Write-Host "RESULT: FAIL (1 issue(s))"
  exit 1
}
& powershell -NoProfile -ExecutionPolicy Bypass -File $Active
$code = $LASTEXITCODE
if ($code -eq 0) {
  Write-Host ""
  Write-Host "v014-p3-s2 known false-positive risk documentation complete"
}
exit $code
