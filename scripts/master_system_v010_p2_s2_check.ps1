$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p2-s2 check"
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
  "apps\master-system\web\routes\master\backups\index.html",
  "apps\master-system\web\routes\master\restores\index.html",
  "apps\master-system\route-contracts\backups-route.json",
  "apps\master-system\route-contracts\restores-route.json",
  "docs\architecture\backups-restores-pages.md",
  "docs\acceptance-tests\v010-p2-s2.md",
  "docs\progress\v010-p2-s2-evidence.md",
  "docs\dev-prompts\v010-p2-s2.md",
  "scripts\master_system_v010_p2_s2_check.cmd",
  "scripts\master_system_v010_p2_s2_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\backups\index.html" "Master System Backups"
CheckText "apps\master-system\web\routes\master\backups\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\backups\index.html" "platform-level, not Roadside-only"
CheckText "apps\master-system\web\routes\master\backups\index.html" "No backup execution is built in this slice"

CheckText "apps\master-system\web\routes\master\restores\index.html" "Master System Restores"
CheckText "apps\master-system\web\routes\master\restores\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\restores\index.html" "platform-level, not Roadside-only"
CheckText "apps\master-system\web\routes\master\restores\index.html" "No restore execution is built in this slice"
CheckText "apps\master-system\web\routes\master\restores\index.html" "must never be silent or self-approved"

CheckJsonText "apps\master-system\route-contracts\backups-route.json" '"route": "/master/backups"'
CheckJsonText "apps\master-system\route-contracts\backups-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\backups-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\backups-route.json" '"not_roadside_only": true'
CheckJsonText "apps\master-system\route-contracts\backups-route.json" '"backup execution"'

CheckJsonText "apps\master-system\route-contracts\restores-route.json" '"route": "/master/restores"'
CheckJsonText "apps\master-system\route-contracts\restores-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\restores-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\restores-route.json" '"not_roadside_only": true'
CheckJsonText "apps\master-system\route-contracts\restores-route.json" '"restore execution"'

CheckText "docs\architecture\backups-restores-pages.md" "/master/backups"
CheckText "docs\architecture\backups-restores-pages.md" "/master/restores"
CheckText "docs\architecture\backups-restores-pages.md" "self-hosted-first / local-backup / cloud-host-future"
CheckText "docs\architecture\backups-restores-pages.md" "Live restore operations must never be silent or self-approved"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p2-s1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p2-s2"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p2-s3"'
CheckJsonText "full-roadmap.json" '"backups_route_contract": "apps/master-system/route-contracts/backups-route.json"'
CheckJsonText "full-roadmap.json" '"restores_route_contract": "apps/master-system/route-contracts/restores-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
