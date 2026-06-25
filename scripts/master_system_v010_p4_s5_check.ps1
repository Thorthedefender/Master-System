$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p4-s5 check"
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
  "docs\policies\lab-ai-isolation-rules.md",
  "docs\architecture\lab-ai-isolation-boundary.md",
  "apps\master-system\route-contracts\lab-ai-isolation-rules.json",
  "docs\acceptance-tests\v010-p4-s5.md",
  "docs\progress\v010-p4-s5-evidence.md",
  "docs\dev-prompts\v010-p4-s5.md",
  "scripts\master_system_v010_p4_s5_check.cmd",
  "scripts\master_system_v010_p4_s5_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\policies\lab-ai-isolation-rules.md" "Lab AI must remain isolated until Thor explicitly approves a later execution slice"
CheckText "docs\policies\lab-ai-isolation-rules.md" "No sandbox execution is built in this slice"
CheckText "docs\policies\lab-ai-isolation-rules.md" "No test execution is built in this slice"
CheckText "docs\policies\lab-ai-isolation-rules.md" "No command execution is built in this slice"
CheckText "docs\policies\lab-ai-isolation-rules.md" "No code execution is built in this slice"
CheckText "docs\policies\lab-ai-isolation-rules.md" "No result ingestion is built in this slice"
CheckText "docs\policies\lab-ai-isolation-rules.md" "No approval decisions are built in this slice"
CheckText "docs\policies\lab-ai-isolation-rules.md" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"

CheckText "docs\architecture\lab-ai-isolation-boundary.md" "It does not build Lab AI execution"
CheckText "docs\architecture\lab-ai-isolation-boundary.md" "It does not build sandbox execution"
CheckText "docs\architecture\lab-ai-isolation-boundary.md" "It does not build test execution"
CheckText "docs\architecture\lab-ai-isolation-boundary.md" "It does not build code execution"
CheckText "docs\architecture\lab-ai-isolation-boundary.md" "It does not build result ingestion"
CheckText "docs\architecture\lab-ai-placeholder-routes.md" "v010-p4-s5 Lab AI Isolation Rules"

CheckJsonText "apps\master-system\route-contracts\lab-ai-isolation-rules.json" '"status": "documentation_contract_only"'
CheckJsonText "apps\master-system\route-contracts\lab-ai-isolation-rules.json" '"classification": "MY_EYES_ONLY"'
CheckJsonText "apps\master-system\route-contracts\lab-ai-isolation-rules.json" '"execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-isolation-rules.json" '"test_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-isolation-rules.json" '"command_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-isolation-rules.json" '"sandbox_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-isolation-rules.json" '"code_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-isolation-rules.json" '"result_ingestion_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-isolation-rules.json" '"approval_decisions_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-isolation-rules.json" '"automation_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-isolation-rules.json" '"Lab AI must remain isolated until Thor explicitly approves a later execution slice"'

CheckText "apps\master-system\README.md" "v010-p4-s5 Lab AI Isolation Rules"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p4-s4"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p4-s5"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p4-s6"'
CheckJsonText "full-roadmap.json" '"lab_ai_isolation_rules_contract": "apps/master-system/route-contracts/lab-ai-isolation-rules.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
