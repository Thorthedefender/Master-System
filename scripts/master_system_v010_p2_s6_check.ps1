$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p2-s6 check"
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
  "docs\progress\v010-p2-approval-lock.md",
  "docs\releases\v0.1.0-phase-2-lock.md",
  "docs\planning\phase-2-lock-summary.md",
  "docs\planning\next-phase-preview-v010-p3.md",
  "docs\acceptance-tests\v010-p2-s6.md",
  "docs\progress\v010-p2-s6-evidence.md",
  "docs\dev-prompts\v010-p2-s6.md",
  "scripts\master_system_v010_p2_s6_check.cmd",
  "scripts\master_system_v010_p2_s6_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\progress\v010-p2-approval-lock.md" "v010-p2-s1"
CheckText "docs\progress\v010-p2-approval-lock.md" "v010-p2-s2"
CheckText "docs\progress\v010-p2-approval-lock.md" "v010-p2-s3"
CheckText "docs\progress\v010-p2-approval-lock.md" "v010-p2-s4"
CheckText "docs\progress\v010-p2-approval-lock.md" "v010-p2-s5"
CheckText "docs\progress\v010-p2-approval-lock.md" "v010-p2-s6"
CheckText "docs\progress\v010-p2-approval-lock.md" "/master/apps"
CheckText "docs\progress\v010-p2-approval-lock.md" "/master/environments"
CheckText "docs\progress\v010-p2-approval-lock.md" "/master/backups"
CheckText "docs\progress\v010-p2-approval-lock.md" "/master/restores"
CheckText "docs\progress\v010-p2-approval-lock.md" "/master/updates"
CheckText "docs\progress\v010-p2-approval-lock.md" "/master/releases"
CheckText "docs\progress\v010-p2-approval-lock.md" "/master/migrations"
CheckText "docs\progress\v010-p2-approval-lock.md" "/master/settings"
CheckText "docs\progress\v010-p2-approval-lock.md" "/master/audit"
CheckText "docs\progress\v010-p2-approval-lock.md" "Push updates are disabled and planned only"
CheckText "docs\progress\v010-p2-approval-lock.md" "v010-p3-s1"

CheckText "docs\planning\phase-2-lock-summary.md" "Phase 2 did not build runtime behavior"
CheckText "docs\planning\phase-2-lock-summary.md" "v010-p3-s1"
CheckText "docs\planning\next-phase-preview-v010-p3.md" "This preview does not authorize starting v010-p3 yet"
CheckText "docs\releases\v0.1.0-phase-2-lock.md" "apps/master-system/web/routes/master/audit/index.html"
CheckText "docs\releases\v0.1.0-notes.md" "v010-p2-s6"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p2-s5"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p2-s6"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p3-s1"'
CheckJsonText "full-roadmap.json" '"phase_lock_candidate": "v010-p2"'
CheckJsonText "full-roadmap.json" '"id": "v010-p2-s6"'
CheckJsonText "full-roadmap.json" '"v010_p2_approval_lock": "docs/progress/v010-p2-approval-lock.md"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
