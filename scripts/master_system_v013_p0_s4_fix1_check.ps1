$ErrorActionPreference = "Stop"
Write-Host "Master System v013-p0-s4-fix1 check"
$Slice = Join-Path $PSScriptRoot "master_system_v013_p0_s4_check.ps1"
if (-not (Test-Path $Slice)) {
  Write-Host "FAIL v013-p0-s4 checker missing"
  Write-Host ""
  Write-Host "RESULT: FAIL (1 issue(s))"
  exit 1
}
& powershell -NoProfile -ExecutionPolicy Bypass -File $Slice
exit $LASTEXITCODE
