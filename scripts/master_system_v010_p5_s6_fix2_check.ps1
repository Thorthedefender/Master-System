$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p5-s6-fix2 check"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Write-Host "Repo root: $RepoRoot"

$Original = Join-Path $PSScriptRoot "master_system_v010_p5_s6_check.ps1"
if (-not (Test-Path $Original)) {
  Write-Host "FAIL original v010-p5-s6 check missing"
  Write-Host ""
  Write-Host "RESULT: FAIL (1 issue(s))"
  exit 1
}

& powershell -NoProfile -ExecutionPolicy Bypass -File $Original
$code = $LASTEXITCODE

if ($code -eq 0) {
  Write-Host ""
  Write-Host "v010-p5-s6-fix2 roadmap current_slice fix verified"
  exit 0
}

exit $code
