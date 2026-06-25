$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p2-s1 check"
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
  "apps\master-system\web\routes\master\apps\index.html",
  "apps\master-system\web\routes\master\environments\index.html",
  "apps\master-system\route-contracts\apps-route.json",
  "apps\master-system\route-contracts\environments-route.json",
  "docs\architecture\apps-environments-pages.md",
  "docs\acceptance-tests\v010-p2-s1.md",
  "docs\progress\v010-p2-s1-evidence.md",
  "docs\dev-prompts\v010-p2-s1.md",
  "scripts\master_system_v010_p2_s1_check.cmd",
  "scripts\master_system_v010_p2_s1_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\apps\index.html" "Master System Apps"
CheckText "apps\master-system\web\routes\master\apps\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\apps\index.html" "platform-level, not Roadside-only"
CheckText "apps\master-system\web\routes\master\apps\index.html" "Roadside Market Manager is the first child app"
CheckText "apps\master-system\web\routes\master\apps\index.html" "No live registry is built in this slice"

CheckText "apps\master-system\web\routes\master\environments\index.html" "Master System Environments"
CheckText "apps\master-system\web\routes\master\environments\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\environments\index.html" "Development is for build/test work"
CheckText "apps\master-system\web\routes\master\environments\index.html" "Live is for approved stable operation only"
CheckText "apps\master-system\web\routes\master\environments\index.html" "No live environment control is built in this slice"

CheckJsonText "apps\master-system\route-contracts\apps-route.json" '"route": "/master/apps"'
CheckJsonText "apps\master-system\route-contracts\apps-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\apps-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\apps-route.json" '"not_roadside_only": true'

CheckJsonText "apps\master-system\route-contracts\environments-route.json" '"route": "/master/environments"'
CheckJsonText "apps\master-system\route-contracts\environments-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\environments-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\environments-route.json" '"Development = build/test"'
CheckJsonText "apps\master-system\route-contracts\environments-route.json" '"Live = approved stable operation only"'

CheckText "docs\architecture\apps-environments-pages.md" "/master/apps"
CheckText "docs\architecture\apps-environments-pages.md" "/master/environments"
CheckText "docs\architecture\apps-environments-pages.md" "self-hosted-first / local-backup / cloud-host-future"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p1-s6"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p2-s1"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p2-s2"'
CheckJsonText "full-roadmap.json" '"apps_route_contract": "apps/master-system/route-contracts/apps-route.json"'
CheckJsonText "full-roadmap.json" '"environments_route_contract": "apps/master-system/route-contracts/environments-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
