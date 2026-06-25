$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p1-s2 check"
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

function CheckOptionalFuturePath($rel) {
  $path = Join-Path $RepoRoot $rel
  if (Test-Path $path) {
    Pass "$rel exists in a later approved slice"
  } else {
    Pass "$rel not built yet"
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
  "apps\master-system\web\routes\master\dashboard\index.html",
  "apps\master-system\route-contracts\dashboard-route.json",
  "docs\architecture\dashboard-route-shell.md",
  "docs\acceptance-tests\v010-p1-s2.md",
  "docs\progress\v010-p1-s2-evidence.md",
  "docs\dev-prompts\v010-p1-s2.md",
  "scripts\master_system_v010_p1_s2_check.cmd",
  "scripts\master_system_v010_p1_s2_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\dashboard\index.html" "Master System Dashboard"
CheckText "apps\master-system\web\routes\master\dashboard\index.html" "Private owner/developer"
CheckText "apps\master-system\web\routes\master\dashboard\index.html" "Market Manager Platform"
CheckText "apps\master-system\web\routes\master\dashboard\index.html" "platform-level, not Roadside-only"
CheckText "apps\master-system\web\routes\master\dashboard\index.html" "v010-p1-s2 dashboard route shell only"
CheckText "apps\master-system\web\routes\master\dashboard\index.html" "not active yet"
CheckText "docs\architecture\dashboard-route-shell.md" "The /master/dashboard route is the private dashboard shell"
CheckText "docs\architecture\dashboard-route-shell.md" "The dashboard is platform-level, not Roadside-only"
CheckText "apps\master-system\README.md" "v010-p1-s2 Dashboard Route Shell"
CheckText "scripts\master_system_v010_p1_s1_check.ps1" "CheckOptionalFuturePath"

CheckJsonText "apps\master-system\route-contracts\dashboard-route.json" '"route": "/master/dashboard"'
CheckJsonText "apps\master-system\route-contracts\dashboard-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\dashboard-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\dashboard-route.json" '"not_roadside_only": true'
CheckJsonText "apps\master-system\route-contracts\dashboard-route.json" '"parent_route": "/master"'

CheckOptionalFuturePath "apps\master-system\web\routes\master\control\index.html"
CheckOptionalFuturePath "apps\master-system\web\routes\master\dev\index.html"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p1-s1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p1-s2"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p1-s3"'
CheckJsonText "full-roadmap.json" '"dashboard_route_contract": "apps/master-system/route-contracts/dashboard-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host "RESULT: FAIL ($issues issue(s))"
  exit 1
}
