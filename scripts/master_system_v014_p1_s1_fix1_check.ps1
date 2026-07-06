$ErrorActionPreference = "Stop"
Write-Host "Master System v014-p1-s1-fix1 check"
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
  Write-Host "v014-p1-s1-fix1 current phase checker alignment verified"
}
exit $code
