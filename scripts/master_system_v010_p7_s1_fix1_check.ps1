$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p7-s1-fix1 check"
$Smoke = Join-Path $PSScriptRoot "master_system_smoke_check.ps1"
if (-not (Test-Path $Smoke)) {
  Write-Host "FAIL smoke checker missing"
  Write-Host ""
  Write-Host "RESULT: FAIL (1 issue(s))"
  exit 1
}

& powershell -NoProfile -ExecutionPolicy Bypass -File $Smoke
exit $LASTEXITCODE
