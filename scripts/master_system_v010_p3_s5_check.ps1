$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p3-s5 check"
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
  "apps\master-system\dev-data\do-not-touch-yet.json",
  "apps\master-system\route-contracts\do-not-touch-yet-structure.json",
  "docs\planning\do-not-touch-yet-list.md",
  "docs\architecture\do-not-touch-yet-structure.md",
  "docs\acceptance-tests\v010-p3-s5.md",
  "docs\progress\v010-p3-s5-evidence.md",
  "docs\dev-prompts\v010-p3-s5.md",
  "scripts\master_system_v010_p3_s5_check.cmd",
  "scripts\master_system_v010_p3_s5_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\dev\deferred\index.html" "Do-Not-Touch-Yet Structure"
CheckText "apps\master-system\web\routes\master\dev\deferred\index.html" "No live do-not-touch tracker is built in this slice"
CheckText "apps\master-system\web\routes\master\dev\deferred\index.html" "roadmap mutation"
CheckText "apps\master-system\web\routes\master\dev\deferred\index.html" "AI execution"

CheckJsonText "apps\master-system\dev-data\do-not-touch-yet.json" '"status": "planned_structure_only"'
CheckJsonText "apps\master-system\dev-data\do-not-touch-yet.json" '"classification": "MY_EYES_ONLY"'
CheckJsonText "apps\master-system\dev-data\do-not-touch-yet.json" '"entry_template"'
CheckJsonText "apps\master-system\dev-data\do-not-touch-yet.json" '"id": "dnt-001"'
CheckJsonText "apps\master-system\dev-data\do-not-touch-yet.json" '"id": "dnt-002"'
CheckJsonText "apps\master-system\dev-data\do-not-touch-yet.json" '"id": "dnt-003"'
CheckJsonText "apps\master-system\dev-data\do-not-touch-yet.json" '"id": "dnt-004"'
CheckJsonText "apps\master-system\dev-data\do-not-touch-yet.json" '"id": "dnt-005"'
CheckJsonText "apps\master-system\dev-data\do-not-touch-yet.json" '"live do-not-touch tracker"'
CheckJsonText "apps\master-system\dev-data\do-not-touch-yet.json" '"AI execution"'

CheckJsonText "apps\master-system\route-contracts\do-not-touch-yet-structure.json" '"data_file": "apps/master-system/dev-data/do-not-touch-yet.json"'
CheckJsonText "apps\master-system\route-contracts\do-not-touch-yet-structure.json" '"live do-not-touch tracker"'
CheckJsonText "apps\master-system\route-contracts\do-not-touch-yet-structure.json" '"roadmap mutation"'
CheckJsonText "apps\master-system\route-contracts\do-not-touch-yet-structure.json" '"AI execution"'

CheckJsonText "apps\master-system\route-contracts\deferred-route.json" '"do_not_touch_yet_structure"'
CheckJsonText "apps\master-system\route-contracts\deferred-route.json" '"live_tracker_enabled": false'
CheckJsonText "apps\master-system\route-contracts\deferred-route.json" '"roadmap_mutation_enabled": false'
CheckJsonText "apps\master-system\route-contracts\deferred-route.json" '"ai_execution_enabled": false'

CheckText "docs\planning\do-not-touch-yet-list.md" "Do-not-touch-yet entries must remain locked until Thor explicitly approves a later slice"
CheckText "docs\architecture\do-not-touch-yet-structure.md" "It does not create a live tracker"
CheckText "docs\architecture\do-not-touch-yet-structure.md" "trigger code generation"
CheckText "docs\architecture\dev-console-prompts-deferred-pages.md" "v010-p3-s5 Do-Not-Touch-Yet Structure"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p3-s4"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p3-s5"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p3-s6"'
CheckJsonText "full-roadmap.json" '"do_not_touch_yet_data": "apps/master-system/dev-data/do-not-touch-yet.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
