$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p3-s3 check"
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
  "apps\master-system\web\routes\master\dev\blockers\index.html",
  "apps\master-system\web\routes\master\dev\bugs\index.html",
  "apps\master-system\web\routes\master\dev\evidence\index.html",
  "apps\master-system\route-contracts\blockers-route.json",
  "apps\master-system\route-contracts\bugs-route.json",
  "apps\master-system\route-contracts\evidence-route.json",
  "docs\architecture\dev-console-blockers-bugs-evidence-pages.md",
  "docs\acceptance-tests\v010-p3-s3.md",
  "docs\progress\v010-p3-s3-evidence.md",
  "docs\dev-prompts\v010-p3-s3.md",
  "scripts\master_system_v010_p3_s3_check.cmd",
  "scripts\master_system_v010_p3_s3_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\dev\blockers\index.html" "Master System Dev Blockers"
CheckText "apps\master-system\web\routes\master\dev\blockers\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\dev\blockers\index.html" "No live blocker feed is built in this slice"
CheckText "apps\master-system\web\routes\master\dev\blockers\index.html" "platform-level, not Roadside-only"

CheckText "apps\master-system\web\routes\master\dev\bugs\index.html" "Master System Dev Bugs"
CheckText "apps\master-system\web\routes\master\dev\bugs\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\dev\bugs\index.html" "No live bug feed is built in this slice"
CheckText "apps\master-system\web\routes\master\dev\bugs\index.html" "automated bug fixing"

CheckText "apps\master-system\web\routes\master\dev\evidence\index.html" "Master System Dev Evidence"
CheckText "apps\master-system\web\routes\master\dev\evidence\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\dev\evidence\index.html" "No live evidence feed is built in this slice"
CheckText "apps\master-system\web\routes\master\dev\evidence\index.html" "automatic approval decisions"

CheckJsonText "apps\master-system\route-contracts\blockers-route.json" '"route": "/master/dev/blockers"'
CheckJsonText "apps\master-system\route-contracts\blockers-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\blockers-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\blockers-route.json" '"live blocker feeds"'

CheckJsonText "apps\master-system\route-contracts\bugs-route.json" '"route": "/master/dev/bugs"'
CheckJsonText "apps\master-system\route-contracts\bugs-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\bugs-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\bugs-route.json" '"automated bug fixing"'

CheckJsonText "apps\master-system\route-contracts\evidence-route.json" '"route": "/master/dev/evidence"'
CheckJsonText "apps\master-system\route-contracts\evidence-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\evidence-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\evidence-route.json" '"automatic approval decisions"'

CheckText "docs\architecture\dev-console-blockers-bugs-evidence-pages.md" "/master/dev/blockers"
CheckText "docs\architecture\dev-console-blockers-bugs-evidence-pages.md" "/master/dev/bugs"
CheckText "docs\architecture\dev-console-blockers-bugs-evidence-pages.md" "/master/dev/evidence"
CheckText "docs\architecture\dev-console-blockers-bugs-evidence-pages.md" "No live blocker feed is built in this slice"
CheckText "docs\architecture\dev-console-blockers-bugs-evidence-pages.md" "No live bug feed is built in this slice"
CheckText "docs\architecture\dev-console-blockers-bugs-evidence-pages.md" "No live evidence feed is built in this slice"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p3-s2"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p3-s3"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p3-s4"'
CheckJsonText "full-roadmap.json" '"dev_blockers_route_contract": "apps/master-system/route-contracts/blockers-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
