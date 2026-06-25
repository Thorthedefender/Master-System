$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p4-s4 check"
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
  "docs\policies\master-ai-safety-rules.md",
  "docs\architecture\master-ai-safety-boundary.md",
  "apps\master-system\route-contracts\master-ai-safety-rules.json",
  "docs\acceptance-tests\v010-p4-s4.md",
  "docs\progress\v010-p4-s4-evidence.md",
  "docs\dev-prompts\v010-p4-s4.md",
  "scripts\master_system_v010_p4_s4_check.cmd",
  "scripts\master_system_v010_p4_s4_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\policies\master-ai-safety-rules.md" "Master AI must remain Thor-approved and owner-gated"
CheckText "docs\policies\master-ai-safety-rules.md" "Master AI must not approve itself"
CheckText "docs\policies\master-ai-safety-rules.md" "Master AI must not silently change code"
CheckText "docs\policies\master-ai-safety-rules.md" "No model calls are built in this slice"
CheckText "docs\policies\master-ai-safety-rules.md" "No prompt execution is built in this slice"
CheckText "docs\policies\master-ai-safety-rules.md" "No memory writes are built in this slice"
CheckText "docs\policies\master-ai-safety-rules.md" "No code generation is built in this slice"
CheckText "docs\policies\master-ai-safety-rules.md" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"

CheckText "docs\architecture\master-ai-safety-boundary.md" "It does not build AI execution"
CheckText "docs\architecture\master-ai-safety-boundary.md" "It does not build model calls"
CheckText "docs\architecture\master-ai-safety-boundary.md" "It does not build prompt execution"
CheckText "docs\architecture\master-ai-safety-boundary.md" "It does not build memory writes"
CheckText "docs\architecture\master-ai-safety-boundary.md" "It does not build code generation"
CheckText "docs\architecture\master-ai-placeholder-routes.md" "v010-p4-s4 Master AI Safety Rules"

CheckJsonText "apps\master-system\route-contracts\master-ai-safety-rules.json" '"status": "documentation_contract_only"'
CheckJsonText "apps\master-system\route-contracts\master-ai-safety-rules.json" '"classification": "MY_EYES_ONLY"'
CheckJsonText "apps\master-system\route-contracts\master-ai-safety-rules.json" '"execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-ai-safety-rules.json" '"model_calls_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-ai-safety-rules.json" '"prompt_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-ai-safety-rules.json" '"memory_writes_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-ai-safety-rules.json" '"learning_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-ai-safety-rules.json" '"code_generation_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-ai-safety-rules.json" '"self_approval_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-ai-safety-rules.json" '"automation_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-ai-safety-rules.json" '"Master AI must not approve itself"'

CheckText "apps\master-system\README.md" "v010-p4-s4 Master AI Safety Rules"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p4-s3"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p4-s4"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p4-s5"'
CheckJsonText "full-roadmap.json" '"master_ai_safety_rules_contract": "apps/master-system/route-contracts/master-ai-safety-rules.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
