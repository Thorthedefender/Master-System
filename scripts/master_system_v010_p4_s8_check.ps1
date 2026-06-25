$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p4-s8 check"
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
  "apps\master-system\web\routes\master\ai\approval-gate\index.html",
  "apps\master-system\route-contracts\ai-approval-gate-route.json",
  "docs\architecture\ai-approval-gate-placeholder.md",
  "docs\policies\ai-approval-gate-rules.md",
  "docs\acceptance-tests\v010-p4-s8.md",
  "docs\progress\v010-p4-s8-evidence.md",
  "docs\dev-prompts\v010-p4-s8.md",
  "scripts\master_system_v010_p4_s8_check.cmd",
  "scripts\master_system_v010_p4_s8_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\ai\approval-gate\index.html" "Master System AI Approval Gate"
CheckText "apps\master-system\web\routes\master\ai\approval-gate\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\ai\approval-gate\index.html" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"
CheckText "apps\master-system\web\routes\master\ai\approval-gate\index.html" "No approval decisions are built in this slice"
CheckText "apps\master-system\web\routes\master\ai\approval-gate\index.html" "No automatic approvals are built in this slice"
CheckText "apps\master-system\web\routes\master\ai\approval-gate\index.html" "No self-approval is built in this slice"
CheckText "apps\master-system\web\routes\master\ai\approval-gate\index.html" "No handoff execution is built in this slice"
CheckText "apps\master-system\web\routes\master\ai\approval-gate\index.html" "No AI execution is built in this slice"
CheckText "apps\master-system\web\routes\master\ai\approval-gate\index.html" "No code changes are built in this slice"
CheckText "apps\master-system\web\routes\master\ai\approval-gate\index.html" "platform-level, not Roadside-only"

CheckJsonText "apps\master-system\route-contracts\ai-approval-gate-route.json" '"route": "/master/ai/approval-gate"'
CheckJsonText "apps\master-system\route-contracts\ai-approval-gate-route.json" '"status": "placeholder_shell"'
CheckJsonText "apps\master-system\route-contracts\ai-approval-gate-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\ai-approval-gate-route.json" '"approval_decisions_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-approval-gate-route.json" '"automatic_approvals_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-approval-gate-route.json" '"self_approval_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-approval-gate-route.json" '"handoff_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-approval-gate-route.json" '"ai_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-approval-gate-route.json" '"code_changes_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-approval-gate-route.json" '"automation_enabled": false'

CheckText "docs\architecture\ai-approval-gate-placeholder.md" "/master/ai/approval-gate"
CheckText "docs\architecture\ai-approval-gate-placeholder.md" "No approval decisions are built in this slice"
CheckText "docs\architecture\ai-approval-gate-placeholder.md" "No automatic approvals are built in this slice"
CheckText "docs\architecture\ai-approval-gate-placeholder.md" "No self-approval is built in this slice"
CheckText "docs\architecture\ai-approval-gate-placeholder.md" "No code changes are built in this slice"
CheckText "docs\policies\ai-approval-gate-rules.md" "Thor remains final approval authority"
CheckText "docs\policies\ai-approval-gate-rules.md" "No approval decisions are built in this slice"
CheckText "docs\architecture\ai-handoff-boundary-structure.md" "v010-p4-s8 AI Approval Gate Placeholder"
CheckText "docs\architecture\master-ai-safety-boundary.md" "v010-p4-s8 AI Approval Gate Placeholder"

CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"ai_approval_gate_placeholder"'
CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"route": "/master/ai/approval-gate"'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"ai_approval_gate_placeholder"'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"automatic_approvals_enabled": false'

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p4-s7"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p4-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p4-s9"'
CheckJsonText "full-roadmap.json" '"ai_approval_gate_route_contract": "apps/master-system/route-contracts/ai-approval-gate-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
