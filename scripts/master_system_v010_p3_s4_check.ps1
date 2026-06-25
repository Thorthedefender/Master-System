$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p3-s4 check"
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
  "apps\master-system\web\routes\master\dev\prompts\index.html",
  "apps\master-system\web\routes\master\dev\deferred\index.html",
  "apps\master-system\route-contracts\prompts-route.json",
  "apps\master-system\route-contracts\deferred-route.json",
  "docs\architecture\dev-console-prompts-deferred-pages.md",
  "docs\acceptance-tests\v010-p3-s4.md",
  "docs\progress\v010-p3-s4-evidence.md",
  "docs\dev-prompts\v010-p3-s4.md",
  "scripts\master_system_v010_p3_s4_check.cmd",
  "scripts\master_system_v010_p3_s4_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\dev\prompts\index.html" "Master System Dev Prompts"
CheckText "apps\master-system\web\routes\master\dev\prompts\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\dev\prompts\index.html" "No live prompt feed is built in this slice"
CheckText "apps\master-system\web\routes\master\dev\prompts\index.html" "platform-level, not Roadside-only"
CheckText "apps\master-system\web\routes\master\dev\prompts\index.html" "prompt execution"

CheckText "apps\master-system\web\routes\master\dev\deferred\index.html" "Master System Dev Deferred"
CheckText "apps\master-system\web\routes\master\dev\deferred\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\dev\deferred\index.html" "No live deferred tracker is built in this slice"
CheckText "apps\master-system\web\routes\master\dev\deferred\index.html" "platform-level, not Roadside-only"
CheckText "apps\master-system\web\routes\master\dev\deferred\index.html" "roadmap mutation"

CheckJsonText "apps\master-system\route-contracts\prompts-route.json" '"route": "/master/dev/prompts"'
CheckJsonText "apps\master-system\route-contracts\prompts-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\prompts-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\prompts-route.json" '"prompt execution"'
CheckJsonText "apps\master-system\route-contracts\prompts-route.json" '"AI execution"'

CheckJsonText "apps\master-system\route-contracts\deferred-route.json" '"route": "/master/dev/deferred"'
CheckJsonText "apps\master-system\route-contracts\deferred-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\deferred-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\deferred-route.json" '"live deferred trackers"'
CheckJsonText "apps\master-system\route-contracts\deferred-route.json" '"roadmap mutation"'

CheckText "docs\architecture\dev-console-prompts-deferred-pages.md" "/master/dev/prompts"
CheckText "docs\architecture\dev-console-prompts-deferred-pages.md" "/master/dev/deferred"
CheckText "docs\architecture\dev-console-prompts-deferred-pages.md" "No live prompt feed is built in this slice"
CheckText "docs\architecture\dev-console-prompts-deferred-pages.md" "No live deferred tracker is built in this slice"
CheckText "docs\architecture\dev-console-prompts-deferred-pages.md" "generate code automatically"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p3-s3"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p3-s4"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p3-s5"'
CheckJsonText "full-roadmap.json" '"dev_prompts_route_contract": "apps/master-system/route-contracts/prompts-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
