$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p6-s4 check"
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
  "docs\acceptance-tests\phase-6-architecture-acceptance-checklist.md",
  "docs\acceptance-tests\v010-p6-s4.md",
  "docs\progress\v010-p6-s4-evidence.md",
  "docs\dev-prompts\v010-p6-s4.md",
  "scripts\master_system_v010_p6_s4_check.cmd",
  "scripts\master_system_v010_p6_s4_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\acceptance-tests\phase-6-architecture-acceptance-checklist.md" "v010-p6-s4 - Add acceptance checklist"
CheckText "docs\acceptance-tests\phase-6-architecture-acceptance-checklist.md" "Master System is identified as MY EYES ONLY"
CheckText "docs\acceptance-tests\phase-6-architecture-acceptance-checklist.md" "platform-level, not Roadside-only"
CheckText "docs\acceptance-tests\phase-6-architecture-acceptance-checklist.md" "self-hosted-first, local-backup, cloud-host-future"
CheckText "docs\acceptance-tests\phase-6-architecture-acceptance-checklist.md" "docs/architecture/master-system-overview.md"
CheckText "docs\acceptance-tests\phase-6-architecture-acceptance-checklist.md" "docs/architecture/ai-risk-and-rollback-planned-architecture.md"
CheckText "docs\acceptance-tests\phase-6-architecture-acceptance-checklist.md" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"
CheckText "docs\acceptance-tests\phase-6-architecture-acceptance-checklist.md" "No runtime server is built in this slice"
CheckText "docs\acceptance-tests\phase-6-architecture-acceptance-checklist.md" "No API listener is built in this slice"
CheckText "docs\acceptance-tests\phase-6-architecture-acceptance-checklist.md" "No AI execution is built in this slice"
CheckText "docs\acceptance-tests\phase-6-architecture-acceptance-checklist.md" "No dangerous automation is built in this slice"
CheckText "apps\master-system\README.md" "v010-p6-s4 Acceptance Checklist"
CheckText "docs\progress\v010-p6-s4-evidence.md" "RESULT: PASS"
CheckText "docs\releases\v0.1.0-notes.md" "v010-p6-s4 - Add acceptance checklist"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p6-s3"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p6-s4"'
CheckJsonText "full-roadmap.json" '"current_status": "ready_for_thor_review"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p6-s5"'
CheckJsonText "full-roadmap.json" '"current_phase": "v010-p6"'
CheckJsonText "full-roadmap.json" '"phase_6_architecture_acceptance_checklist": "docs/acceptance-tests/phase-6-architecture-acceptance-checklist.md"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
