$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p1-s1 check"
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
  "apps\master-system\web\routes\master\index.html",
  "apps\master-system\route-contracts\master-route.json",
  "docs\architecture\master-route-shell.md",
  "docs\acceptance-tests\v010-p1-s1.md",
  "docs\progress\v010-p1-s1-evidence.md",
  "docs\dev-prompts\v010-p1-s1.md",
  "scripts\master_system_v010_p1_s1_check.cmd",
  "scripts\master_system_v010_p1_s1_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\index.html" "Master System"
CheckText "apps\master-system\web\routes\master\index.html" "Private owner/developer"
CheckText "apps\master-system\web\routes\master\index.html" "Market Manager Platform"
CheckText "apps\master-system\web\routes\master\index.html" "platform-level, not Roadside-only"
CheckText "apps\master-system\web\routes\master\index.html" "v010-p1-s1 route shell only"
CheckText "docs\architecture\master-route-shell.md" "The `/master` route is the private entry shell"
CheckText "docs\architecture\master-route-shell.md" "The Master System must not be treated as Roadside-only"
CheckText "apps\master-system\README.md" "Current Route Shells"

CheckJsonText "apps\master-system\route-contracts\master-route.json" '"route": "/master"'
CheckJsonText "apps\master-system\route-contracts\master-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\master-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\master-route.json" '"not_roadside_only": true'

CheckOptionalFuturePath "apps\master-system\web\routes\master\dashboard\index.html"
CheckOptionalFuturePath "apps\master-system\web\routes\master\control\index.html"
CheckOptionalFuturePath "apps\master-system\web\routes\master\dev\index.html"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p0-s6"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p1-s1"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p1-s2"'
CheckJsonText "full-roadmap.json" '"current_phase": "v010-p1"'
CheckJsonText "full-roadmap.json" '"master_route_contract": "apps/master-system/route-contracts/master-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host "RESULT: FAIL ($issues issue(s))"
  exit 1
}
