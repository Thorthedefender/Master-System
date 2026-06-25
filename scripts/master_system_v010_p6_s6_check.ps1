$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p6-s6 check"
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
  "docs\governance\phase-6-approval-lock.md",
  "docs\progress\v010-p6-s6-evidence.md",
  "docs\acceptance-tests\v010-p6-s6.md",
  "docs\dev-prompts\v010-p6-s6.md",
  "scripts\master_system_v01_check.cmd",
  "scripts\master_system_v01_check.ps1",
  "scripts\master_system_v010_p6_s6_check.cmd",
  "scripts\master_system_v010_p6_s6_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\governance\phase-6-approval-lock.md" "Phase 6 is complete through v010-p6-s5"
CheckText "docs\governance\phase-6-approval-lock.md" "Phase 6 is not extended in this slice"
CheckText "docs\governance\phase-6-approval-lock.md" "v010-p6-s1 - Add architecture docs"
CheckText "docs\governance\phase-6-approval-lock.md" "v010-p6-s5 - Add master_system_v01_check.cmd"
CheckText "docs\governance\phase-6-approval-lock.md" "scripts/master_system_v01_check.cmd"
CheckText "docs\governance\phase-6-approval-lock.md" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"
CheckText "docs\governance\phase-6-approval-lock.md" "No runtime server is built in this slice"
CheckText "docs\governance\phase-6-approval-lock.md" "No API listener is built in this slice"
CheckText "docs\governance\phase-6-approval-lock.md" "No AI execution is built in this slice"
CheckText "docs\governance\phase-6-approval-lock.md" "No dangerous automation is built in this slice"
CheckText "docs\governance\phase-6-approval-lock.md" "v010-p7-s1 - Run smoke check"

CheckText "docs\progress\v010-p6-s6-evidence.md" "Phase 6 approval lock"
CheckText "docs\progress\v010-p6-s6-evidence.md" "RESULT: PASS"
CheckText "apps\master-system\README.md" "v010-p6-s6 Phase 6 Approval Lock"
CheckText "docs\releases\v0.1.0-notes.md" "v010-p6-s6 - Phase 6 approval lock"

CheckText "scripts\master_system_v01_check.ps1" "v010-p6-s6"
CheckText "scripts\master_system_v01_check.ps1" "phase-6-approval-lock.md"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p6-s5"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p6-s6"'
CheckJsonText "full-roadmap.json" '"current_status": "ready_for_thor_review"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p7-s1"'
CheckJsonText "full-roadmap.json" '"current_phase": "v010-p6"'
CheckJsonText "full-roadmap.json" '"phase_6_extended": false'
CheckJsonText "full-roadmap.json" '"phase_6_complete_through": "v010-p6-s5"'
CheckJsonText "full-roadmap.json" '"phase_6_lock_candidate": "v010-p6-s6"'
CheckJsonText "full-roadmap.json" '"phase_6_approval_lock": "docs/governance/phase-6-approval-lock.md"'
CheckJsonText "full-roadmap.json" '"id": "v010-p6-s6"'
CheckJsonText "full-roadmap.json" '"locks_phase": "v010-p6"'

$TopLevel = Join-Path $PSScriptRoot "master_system_v01_check.ps1"
if (Test-Path $TopLevel) {
  Write-Host ""
  Write-Host "Running top-level v0.1 foundation checker from Phase 6 lock..."
  & powershell -NoProfile -ExecutionPolicy Bypass -File $TopLevel
  if ($LASTEXITCODE -ne 0) {
    Fail "top-level v0.1 foundation checker failed"
  }
} else {
  Fail "top-level v0.1 foundation checker missing"
}

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
