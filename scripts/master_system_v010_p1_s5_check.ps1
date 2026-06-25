$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p1-s5 check"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Write-Host "Repo root: $RepoRoot"

$issues = 0

function Pass($msg) {
  Write-Host "PASS $msg"
}

function Fail($msg) {
  Write-Host "FAIL $msg"
  $script:issues += 1
}

function CheckPath($rel) {
  $path = Join-Path $RepoRoot $rel
  if (Test-Path $path) {
    Pass "$rel exists"
  } else {
    Fail "$rel missing"
  }
}

function CheckText($rel, $needle) {
  $path = Join-Path $RepoRoot $rel
  if (-not (Test-Path $path)) {
    Fail "$rel missing"
    return
  }
  $text = Get-Content $path -Raw
  if ($text.Contains($needle)) {
    Pass "$rel contains [$needle]"
  } else {
    Fail "missing text [$needle] in $rel"
  }
}

function CheckJsonText($rel, $needle) {
  $path = Join-Path $RepoRoot $rel
  if (-not (Test-Path $path)) {
    Fail "$rel missing"
    return
  }
  try {
    $raw = Get-Content $path -Raw
    $null = $raw | ConvertFrom-Json
    if ($raw.Contains($needle)) {
      Pass "$rel valid JSON and contains [$needle]"
    } else {
      Fail "missing JSON text [$needle] in $rel"
    }
  } catch {
    Fail "$rel is not valid JSON"
  }
}

$requiredPaths = @(
  "apps\master-system\route-contracts\private-access-policy.json",
  "docs\architecture\private-access-boundary.md",
  "docs\acceptance-tests\v010-p1-s5.md",
  "docs\progress\v010-p1-s5-evidence.md",
  "docs\dev-prompts\v010-p1-s5.md",
  "scripts\master_system_v010_p1_s5_check.cmd",
  "scripts\master_system_v010_p1_s5_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

$currentRouteShells = @(
  "apps\master-system\web\routes\master\index.html",
  "apps\master-system\web\routes\master\dashboard\index.html",
  "apps\master-system\web\routes\master\control\index.html",
  "apps\master-system\web\routes\master\dev\index.html"
)

foreach ($rel in $currentRouteShells) {
  CheckText $rel "MY EYES ONLY"
  CheckText $rel "Thor as owner/developer only"
  CheckText $rel "not public-facing"
  CheckText $rel "Thor-approved and owner-gated"
}

$currentContracts = @(
  "apps\master-system\route-contracts\master-route.json",
  "apps\master-system\route-contracts\dashboard-route.json",
  "apps\master-system\route-contracts\control-route.json",
  "apps\master-system\route-contracts\dev-route.json"
)

foreach ($rel in $currentContracts) {
  CheckJsonText $rel '"access_policy"'
  CheckJsonText $rel '"classification": "MY_EYES_ONLY"'
  CheckJsonText $rel '"public_facing": false'
  CheckJsonText $rel '"audience": "Thor owner/developer only"'
}

CheckJsonText "apps\master-system\route-contracts\private-access-policy.json" '"classification": "MY_EYES_ONLY"'
CheckJsonText "apps\master-system\route-contracts\private-access-policy.json" '"public_facing": false'
CheckJsonText "apps\master-system\route-contracts\private-access-policy.json" '"customers"'
CheckJsonText "apps\master-system\route-contracts\private-access-policy.json" '"vendors"'
CheckJsonText "apps\master-system\route-contracts\private-access-policy.json" '"suppliers"'
CheckJsonText "apps\master-system\route-contracts\private-access-policy.json" '"employees"'
CheckJsonText "apps\master-system\route-contracts\private-access-policy.json" '"clients"'
CheckJsonText "apps\master-system\route-contracts\private-access-policy.json" '"outside users"'

CheckText "docs\architecture\private-access-boundary.md" "MY EYES ONLY"
CheckText "docs\architecture\private-access-boundary.md" "The Master System is not public-facing"
CheckText "docs\architecture\private-access-boundary.md" "Thor-approved and owner-gated"
CheckText "docs\architecture\private-access-boundary.md" "authentication runtime"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p1-s4"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p1-s5"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p1-s6"'
CheckJsonText "full-roadmap.json" '"private_access_policy": "apps/master-system/route-contracts/private-access-policy.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host "RESULT: FAIL ($issues issue(s))"
  exit 1
}
