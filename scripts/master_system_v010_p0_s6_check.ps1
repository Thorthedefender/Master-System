$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p0-s6 check"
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
  "docs\progress\v010-p0-approval-lock.md",
  "docs\releases\v0.1.0-phase-0-lock.md",
  "docs\planning\phase-lock-rules.md",
  "docs\planning\next-phase-preview-v010-p1.md",
  "docs\acceptance-tests\v010-p0-s6.md",
  "docs\progress\v010-p0-s6-evidence.md",
  "docs\dev-prompts\v010-p0-s6.md",
  "scripts\master_system_v010_p0_s6_check.cmd",
  "scripts\master_system_v010_p0_s6_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\progress\v010-p0-approval-lock.md" "v010-p0-s1"
CheckText "docs\progress\v010-p0-approval-lock.md" "v010-p0-s2"
CheckText "docs\progress\v010-p0-approval-lock.md" "v010-p0-s3"
CheckText "docs\progress\v010-p0-approval-lock.md" "v010-p0-s4"
CheckText "docs\progress\v010-p0-approval-lock.md" "v010-p0-s5"
CheckText "docs\progress\v010-p0-approval-lock.md" "v010-p0-s6"
CheckText "docs\progress\v010-p0-approval-lock.md" "v010-p1-s1 — Create /master route shell"
CheckText "docs\planning\phase-lock-rules.md" "All required slices in the phase are approved"
CheckText "docs\planning\phase-lock-rules.md" "A phase lock does not authorize future runtime features"
CheckText "docs\planning\next-phase-preview-v010-p1.md" "This preview does not authorize starting v010-p1 yet"
CheckText "docs\releases\v0.1.0-phase-0-lock.md" "Runtime app shell"
CheckText "docs\releases\v0.1.0-notes.md" "v010-p0-s6 — v0.1 Phase 0 approval lock"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p0-s5"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p0-s6"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p1-s1"'
CheckJsonText "full-roadmap.json" '"phase_lock_candidate": "v010-p0"'
CheckJsonText "full-roadmap.json" '"id": "v010-p0-s6"'
CheckJsonText "full-roadmap.json" '"v010_p0_approval_lock": "docs/progress/v010-p0-approval-lock.md"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host "RESULT: FAIL ($issues issue(s))"
  exit 1
}
