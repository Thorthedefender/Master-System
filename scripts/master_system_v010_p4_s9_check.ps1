$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p4-s9 check"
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
  "apps\master-system\web\routes\master\ai\review-queue\index.html",
  "apps\master-system\dev-data\ai-review-queue.json",
  "apps\master-system\route-contracts\ai-review-queue-route.json",
  "docs\architecture\ai-review-queue-placeholder.md",
  "docs\policies\ai-review-queue-rules.md",
  "docs\acceptance-tests\v010-p4-s9.md",
  "docs\progress\v010-p4-s9-evidence.md",
  "docs\dev-prompts\v010-p4-s9.md",
  "scripts\master_system_v010_p4_s9_check.cmd",
  "scripts\master_system_v010_p4_s9_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "Master System AI Review Queue"
CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"
CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "No queue processing is built in this slice"
CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "No live queue ingestion is built in this slice"
CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "No approval decisions are built in this slice"
CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "No handoff execution is built in this slice"
CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "No AI execution is built in this slice"
CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "No code changes are built in this slice"
CheckText "apps\master-system\web\routes\master\ai\review-queue\index.html" "platform-level, not Roadside-only"

CheckJsonText "apps\master-system\dev-data\ai-review-queue.json" '"status": "planned_structure_only"'
CheckJsonText "apps\master-system\dev-data\ai-review-queue.json" '"id": "ai-review-001"'
CheckJsonText "apps\master-system\dev-data\ai-review-queue.json" '"No queue processing is built in this slice."'
CheckJsonText "apps\master-system\dev-data\ai-review-queue.json" '"No approval decisions are built in this slice."'

CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"route": "/master/ai/review-queue"'
CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"status": "placeholder_shell"'
CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"data_file": "apps/master-system/dev-data/ai-review-queue.json"'
CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"queue_processing_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"live_queue_ingestion_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"approval_decisions_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"ai_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"code_changes_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-review-queue-route.json" '"automation_enabled": false'

CheckText "docs\architecture\ai-review-queue-placeholder.md" "/master/ai/review-queue"
CheckText "docs\architecture\ai-review-queue-placeholder.md" "No queue processing is built in this slice"
CheckText "docs\architecture\ai-review-queue-placeholder.md" "No live queue ingestion is built in this slice"
CheckText "docs\architecture\ai-review-queue-placeholder.md" "No code changes are built in this slice"
CheckText "docs\policies\ai-review-queue-rules.md" "No queue processing is built in this slice"
CheckText "docs\policies\ai-review-queue-rules.md" "No queue item mutation is built in this slice"
CheckText "docs\architecture\ai-approval-gate-placeholder.md" "v010-p4-s9 AI Review Queue Placeholder"
CheckText "docs\architecture\ai-handoff-boundary-structure.md" "v010-p4-s9 AI Review Queue Placeholder"

CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"ai_review_queue_placeholder"'
CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"route": "/master/ai/review-queue"'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"ai_review_queue_placeholder"'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"queue_processing_enabled": false'

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p4-s8"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p4-s9"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p4-s10"'
CheckJsonText "full-roadmap.json" '"ai_review_queue_route_contract": "apps/master-system/route-contracts/ai-review-queue-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
