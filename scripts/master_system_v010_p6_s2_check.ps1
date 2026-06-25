$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p6-s2 check"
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
  "docs\architecture\master-ai-planned-architecture.md",
  "docs\architecture\lab-ai-planned-architecture.md",
  "docs\architecture\local-model-planned-architecture.md",
  "docs\architecture\ai-handoff-planned-architecture.md",
  "docs\architecture\ai-risk-and-rollback-planned-architecture.md",
  "docs\acceptance-tests\v010-p6-s2.md",
  "docs\progress\v010-p6-s2-evidence.md",
  "docs\dev-prompts\v010-p6-s2.md",
  "scripts\master_system_v010_p6_s2_check.cmd",
  "scripts\master_system_v010_p6_s2_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\architecture\master-ai-planned-architecture.md" "Master AI must not approve itself"
CheckText "docs\architecture\master-ai-planned-architecture.md" "No model calls are built in this slice"
CheckText "docs\architecture\master-ai-planned-architecture.md" "No dangerous automation is built in this slice"
CheckText "docs\architecture\lab-ai-planned-architecture.md" "No Lab AI execution is built in this slice"
CheckText "docs\architecture\lab-ai-planned-architecture.md" "No test execution is built in this slice"
CheckText "docs\architecture\local-model-planned-architecture.md" "No local model updates are built in this slice"
CheckText "docs\architecture\local-model-planned-architecture.md" "No model training is built in this slice"
CheckText "docs\architecture\ai-handoff-planned-architecture.md" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"
CheckText "docs\architecture\ai-handoff-planned-architecture.md" "No handoff execution is built in this slice"
CheckText "docs\architecture\ai-risk-and-rollback-planned-architecture.md" "No automatic rollback is built in this slice"
CheckText "docs\architecture\ai-risk-and-rollback-planned-architecture.md" "No code changes are built in this slice"
CheckText "docs\architecture\safety-and-approval-boundary.md" "v010-p6-s2 AI Planned Architecture Carry-Forward"
CheckText "apps\master-system\README.md" "v010-p6-s2 AI Planned Architecture Docs"
CheckText "docs\progress\v010-p6-s2-evidence.md" "RESULT: PASS"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p6-s1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p6-s2"'
CheckJsonText "full-roadmap.json" '"current_status": "ready_for_thor_review"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p6-s3"'
CheckJsonText "full-roadmap.json" '"current_phase": "v010-p6"'
CheckJsonText "full-roadmap.json" '"architecture_master_ai_planned": "docs/architecture/master-ai-planned-architecture.md"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
