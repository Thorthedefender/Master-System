$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p5-s6 check"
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
  "docs\governance\phase-5-approval-lock.md",
  "docs\progress\v010-p5-s6-evidence.md",
  "docs\acceptance-tests\v010-p5-s6.md",
  "docs\dev-prompts\v010-p5-s6.md",
  "docs\architecture\api-placeholder-layer.md",
  "scripts\master_system_v010_p5_s6_check.cmd",
  "scripts\master_system_v010_p5_s6_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\governance\phase-5-approval-lock.md" "Phase 5 is complete through v010-p5-s5"
CheckText "docs\governance\phase-5-approval-lock.md" "Phase 5 is not extended in this slice"
CheckText "docs\governance\phase-5-approval-lock.md" "v010-p5-s1 - Add /health"
CheckText "docs\governance\phase-5-approval-lock.md" "v010-p5-s5 - Add AI/Lab/Edge placeholder API routes"
CheckText "docs\governance\phase-5-approval-lock.md" "GET /health"
CheckText "docs\governance\phase-5-approval-lock.md" "GET /master/edge/status"
CheckText "docs\governance\phase-5-approval-lock.md" "No runtime server"
CheckText "docs\governance\phase-5-approval-lock.md" "No API listener"
CheckText "docs\governance\phase-5-approval-lock.md" "No AI execution"
CheckText "docs\governance\phase-5-approval-lock.md" "No dangerous automation"
CheckText "docs\governance\phase-5-approval-lock.md" "v010-p6-s1 - Add architecture docs"

CheckText "docs\progress\v010-p5-s6-evidence.md" "Phase 5 approval lock"
CheckText "docs\progress\v010-p5-s6-evidence.md" "RESULT: PASS"
CheckText "docs\architecture\api-placeholder-layer.md" "v010-p5-s6 Phase 5 Approval Lock"
CheckText "apps\master-system\README.md" "v010-p5-s6 Phase 5 Approval Lock"
CheckText "full-roadmap.md" "Current Linear Development Progress - v010-p5-s6"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p5-s5"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p5-s6"'
CheckJsonText "full-roadmap.json" '"current_status": "ready_for_thor_review"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p6-s1"'
CheckJsonText "full-roadmap.json" '"current_phase": "v010-p5"'
CheckJsonText "full-roadmap.json" '"phase_5_extended": false'
CheckJsonText "full-roadmap.json" '"phase_5_complete_through": "v010-p5-s5"'
CheckJsonText "full-roadmap.json" '"phase_5_lock_candidate": "v010-p5-s6"'
CheckJsonText "full-roadmap.json" '"phase_5_approval_lock": "docs/governance/phase-5-approval-lock.md"'
CheckJsonText "full-roadmap.json" '"id": "v010-p5-s6"'
CheckJsonText "full-roadmap.json" '"locks_phase": "v010-p5"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
