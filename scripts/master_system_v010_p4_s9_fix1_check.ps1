$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p4-s9-fix1 check"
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
  "docs\governance\phase-4-roadmap-correction.md",
  "docs\progress\v010-p4-s9-fix1-evidence.md",
  "docs\acceptance-tests\v010-p4-s9-fix1.md",
  "docs\dev-prompts\v010-p4-s9-fix1.md",
  "apps\master-system\dev-data\ai-review-queue.json",
  "apps\master-system\route-contracts\ai-review-queue-route.json",
  "apps\master-system\web\routes\master\ai\review-queue\index.html",
  "scripts\master_system_v010_p4_s9_fix1_check.cmd",
  "scripts\master_system_v010_p4_s9_fix1_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\governance\phase-4-roadmap-correction.md" "Phase 4 is not extended"
CheckText "docs\governance\phase-4-roadmap-correction.md" "v010-p4-s9 was owner-questioned as roadmap drift"
CheckText "docs\governance\phase-4-roadmap-correction.md" "v010-p4-s9 is deferred and not approved as active Phase 4 scope"
CheckText "docs\governance\phase-4-roadmap-correction.md" "v010-p4-s10 is not valid next work"
CheckText "docs\governance\phase-4-roadmap-correction.md" "Phase 4 is complete through v010-p4-s8"
CheckText "docs\governance\phase-4-roadmap-correction.md" "The next valid planned slice is v010-p5-s1 - Add /health"
CheckText "docs\governance\phase-4-roadmap-correction.md" "Do not auto-extend a phase when no next slice is listed"

CheckText "docs\progress\v010-p4-s9-fix1-evidence.md" "Phase 4 is not extended"
CheckText "docs\progress\v010-p4-s9-fix1-evidence.md" "RESULT: PASS"

CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "Master System AI Review Queue - Deferred"
CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "v010-p4-s9 was owner-questioned as roadmap drift"
CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "Phase 4 is not extended"
CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "No queue processing is built in this slice"
CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "No dangerous automation is built in this slice"

CheckJsonText "apps\master-system\dev-data\ai-review-queue.json" '"status": "deferred_roadmap_drift"'
CheckJsonText "apps\master-system\dev-data\ai-review-queue.json" '"phase_4_extension": false'
CheckJsonText "apps\master-system\dev-data\ai-review-queue.json" '"phase_4_complete_through": "v010-p4-s8"'
CheckJsonText "apps\master-system\dev-data\ai-review-queue.json" '"owner_decision": "Phase 4 is not extended."'
CheckJsonText "apps\master-system\dev-data\ai-review-queue.json" '"next_valid_slice": "v010-p5-s1 - Add /health"'

CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"status": "deferred_roadmap_drift"'
CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"phase_4_extension": false'
CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"queue_processing_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"ai_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"automation_enabled": false'

CheckJsonText "full-roadmap.json" '"current_slice": "v010-p4-s9-fix1"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p5-s1"'
CheckJsonText "full-roadmap.json" '"phase_4_extended": false'
CheckJsonText "full-roadmap.json" '"phase_4_complete_through": "v010-p4-s8"'
CheckJsonText "full-roadmap.json" '"roadmap_drift_corrected": true'
CheckJsonText "full-roadmap.json" '"drifted_slice": "v010-p4-s9"'
CheckJsonText "full-roadmap.json" '"invalid_next_slice_removed": "v010-p4-s10"'
CheckJsonText "full-roadmap.json" '"id": "v010-p4-s9-fix1"'
CheckJsonText "full-roadmap.json" '"status": "deferred_roadmap_drift"'
CheckJsonText "full-roadmap.json" '"phase_4_roadmap_correction": "docs/governance/phase-4-roadmap-correction.md"'

CheckText "full-roadmap.md" "Current Linear Development Progress - v010-p4-s9-fix1"
CheckText "apps\master-system\README.md" "v010-p4-s9-fix1 Phase 4 Roadmap Correction"

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
