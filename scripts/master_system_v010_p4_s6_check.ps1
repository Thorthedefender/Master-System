$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p4-s6 check"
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
  "apps\master-system\dev-data\ai-handoff-boundary.json",
  "apps\master-system\route-contracts\ai-handoff-boundary.json",
  "docs\architecture\ai-handoff-boundary-structure.md",
  "docs\policies\ai-handoff-boundary-rules.md",
  "docs\acceptance-tests\v010-p4-s6.md",
  "docs\progress\v010-p4-s6-evidence.md",
  "docs\dev-prompts\v010-p4-s6.md",
  "scripts\master_system_v010_p4_s6_check.cmd",
  "scripts\master_system_v010_p4_s6_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"status": "planned_structure_only"'
CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"ai_flow": "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"'
CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"name": "Local to Master"'
CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"name": "Master to Lab"'
CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"name": "Lab to Thor Approve"'
CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"name": "Thor Approve to Master"'
CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"name": "Master to Local Model"'
CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"No handoff execution is built in this slice."'
CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"No model calls are built in this slice."'
CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"local model updates"'

CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"status": "planned_structure_only"'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"data_file": "apps/master-system/dev-data/ai-handoff-boundary.json"'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"handoff_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"ai_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"master_ai_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"lab_ai_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"model_calls_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"prompt_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"test_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"code_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"local_model_updates_enabled": false'

CheckText "docs\architecture\ai-handoff-boundary-structure.md" "It does not build handoff execution"
CheckText "docs\architecture\ai-handoff-boundary-structure.md" "Local to Master"
CheckText "docs\architecture\ai-handoff-boundary-structure.md" "Master to Local Model"
CheckText "docs\policies\ai-handoff-boundary-rules.md" "No handoff execution is built in this slice"
CheckText "docs\policies\ai-handoff-boundary-rules.md" "No local model updates are built in this slice"
CheckText "docs\architecture\master-ai-safety-boundary.md" "v010-p4-s6 AI Handoff Boundary Structure"
CheckText "docs\architecture\lab-ai-isolation-boundary.md" "v010-p4-s6 AI Handoff Boundary Structure"
CheckText "apps\master-system\README.md" "v010-p4-s6 AI Handoff Boundary Structure"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p4-s5"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p4-s6"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p4-s7"'
CheckJsonText "full-roadmap.json" '"ai_handoff_boundary_data": "apps/master-system/dev-data/ai-handoff-boundary.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
