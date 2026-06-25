$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p6-s1 check"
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
  "docs\architecture\master-system-overview.md",
  "docs\architecture\environment-boundaries.md",
  "docs\architecture\client-server-boundary.md",
  "docs\architecture\data-boundary.md",
  "docs\architecture\safety-and-approval-boundary.md",
  "docs\architecture\edge-watchdog-boundary.md",
  "docs\acceptance-tests\v010-p6-s1.md",
  "docs\progress\v010-p6-s1-evidence.md",
  "docs\dev-prompts\v010-p6-s1.md",
  "scripts\master_system_v010_p6_s1_check.cmd",
  "scripts\master_system_v010_p6_s1_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\architecture\master-system-overview.md" "Master System is platform-level, not Roadside-only"
CheckText "docs\architecture\master-system-overview.md" "self-hosted-first, local-backup, and cloud-host-future"
CheckText "docs\architecture\master-system-overview.md" "No runtime server is built in this slice"
CheckText "docs\architecture\environment-boundaries.md" "Development is where unfinished work can exist"
CheckText "docs\architecture\environment-boundaries.md" "Live is where approved stable behavior belongs"
CheckText "docs\architecture\client-server-boundary.md" "A static API placeholder contract is not a runtime API endpoint"
CheckText "docs\architecture\data-boundary.md" "No database schema is built in this slice"
CheckText "docs\architecture\safety-and-approval-boundary.md" "Master AI must not approve itself"
CheckText "docs\architecture\safety-and-approval-boundary.md" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"
CheckText "docs\architecture\edge-watchdog-boundary.md" "No edge watchdog checks are built in this slice"
CheckText "apps\master-system\README.md" "v010-p6-s1 Architecture Docs"
CheckText "docs\progress\v010-p6-s1-evidence.md" "RESULT: PASS"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p5-s6"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p6-s1"'
CheckJsonText "full-roadmap.json" '"current_status": "ready_for_thor_review"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p6-s2"'
CheckJsonText "full-roadmap.json" '"current_phase": "v010-p6"'
CheckJsonText "full-roadmap.json" '"architecture_master_system_overview": "docs/architecture/master-system-overview.md"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
