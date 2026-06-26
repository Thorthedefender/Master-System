$ErrorActionPreference = "Stop"

Write-Host "Master System v011-p0-s5 check"
$Smoke = Join-Path $PSScriptRoot "master_system_smoke_check.ps1"
if (-not (Test-Path $Smoke)) {
  Write-Host "FAIL smoke checker missing"
  Write-Host ""
  Write-Host "RESULT: FAIL (1 issue(s))"
  exit 1
}

& powershell -NoProfile -ExecutionPolicy Bypass -File $Smoke
$code = $LASTEXITCODE

if ($code -eq 0) {
  Write-Host ""
  Write-Host "v011-p0-s5 Thor approval-to-begin gate check verified"
}

exit $code
