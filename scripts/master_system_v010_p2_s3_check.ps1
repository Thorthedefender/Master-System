$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p2-s3 check"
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
  "apps\master-system\web\routes\master\updates\index.html",
  "apps\master-system\web\routes\master\releases\index.html",
  "apps\master-system\route-contracts\updates-route.json",
  "apps\master-system\route-contracts\releases-route.json",
  "docs\architecture\updates-releases-pages.md",
  "docs\acceptance-tests\v010-p2-s3.md",
  "docs\progress\v010-p2-s3-evidence.md",
  "docs\dev-prompts\v010-p2-s3.md",
  "scripts\master_system_v010_p2_s3_check.cmd",
  "scripts\master_system_v010_p2_s3_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\updates\index.html" "Master System Updates"
CheckText "apps\master-system\web\routes\master\updates\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\updates\index.html" "platform-level, not Roadside-only"
CheckText "apps\master-system\web\routes\master\updates\index.html" "No update execution is built in this slice"

CheckText "apps\master-system\web\routes\master\releases\index.html" "Master System Releases"
CheckText "apps\master-system\web\routes\master\releases\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\releases\index.html" "platform-level, not Roadside-only"
CheckText "apps\master-system\web\routes\master\releases\index.html" "No release publishing is built in this slice"
CheckText "apps\master-system\web\routes\master\releases\index.html" "must not inherit Roadside version numbers"

CheckJsonText "apps\master-system\route-contracts\updates-route.json" '"route": "/master/updates"'
CheckJsonText "apps\master-system\route-contracts\updates-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\updates-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\updates-route.json" '"not_roadside_only": true'
CheckJsonText "apps\master-system\route-contracts\updates-route.json" '"update execution"'

CheckJsonText "apps\master-system\route-contracts\releases-route.json" '"route": "/master/releases"'
CheckJsonText "apps\master-system\route-contracts\releases-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\releases-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\releases-route.json" '"not_roadside_only": true'
CheckJsonText "apps\master-system\route-contracts\releases-route.json" '"release publishing"'

CheckText "docs\architecture\updates-releases-pages.md" "/master/updates"
CheckText "docs\architecture\updates-releases-pages.md" "/master/releases"
CheckText "docs\architecture\updates-releases-pages.md" "Future apps must start from their own v0.x/v0.1 baselines"
CheckText "docs\architecture\updates-releases-pages.md" "must not inherit Roadside version numbers"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p2-s2"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p2-s3"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p2-s4"'
CheckJsonText "full-roadmap.json" '"updates_route_contract": "apps/master-system/route-contracts/updates-route.json"'
CheckJsonText "full-roadmap.json" '"releases_route_contract": "apps/master-system/route-contracts/releases-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
