$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p6-s5 check"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Write-Host "Repo root: $RepoRoot"

$TopLevel = Join-Path $PSScriptRoot "master_system_v01_check.ps1"
if (-not (Test-Path $TopLevel)) {
  Write-Host "FAIL top-level v0.1 checker missing"
  Write-Host ""
  Write-Host "RESULT: FAIL (1 issue(s))"
  exit 1
}

& powershell -NoProfile -ExecutionPolicy Bypass -File $TopLevel
$code = $LASTEXITCODE

if ($code -ne 0) {
  exit $code
}

Write-Host ""
Write-Host "v010-p6-s5 slice check verified"
exit 0
