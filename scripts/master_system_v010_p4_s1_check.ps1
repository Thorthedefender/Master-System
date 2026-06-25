$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p4-s1 check"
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
  "apps\master-system\web\routes\master\ai\index.html",
  "apps\master-system\web\routes\master\ai\proposals\index.html",
  "apps\master-system\web\routes\master\ai\memory\index.html",
  "apps\master-system\route-contracts\master-ai-route.json",
  "apps\master-system\route-contracts\master-ai-proposals-route.json",
  "apps\master-system\route-contracts\master-ai-memory-route.json",
  "docs\architecture\master-ai-placeholder-routes.md",
  "docs\acceptance-tests\v010-p4-s1.md",
  "docs\progress\v010-p4-s1-evidence.md",
  "docs\dev-prompts\v010-p4-s1.md",
  "scripts\master_system_v010_p4_s1_check.cmd",
  "scripts\master_system_v010_p4_s1_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\ai\index.html" "Master System Master AI"
CheckText "apps\master-system\web\routes\master\ai\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\ai\index.html" "Local → Master → Lab → Thor Approve → Master → Local Model"
CheckText "apps\master-system\web\routes\master\ai\index.html" "No Master AI execution is built in this slice"
CheckText "apps\master-system\web\routes\master\ai\index.html" "model calls"

CheckText "apps\master-system\web\routes\master\ai\proposals\index.html" "Master System Master AI Proposals"
CheckText "apps\master-system\web\routes\master\ai\proposals\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\ai\proposals\index.html" "No proposal execution is built in this slice"
CheckText "apps\master-system\web\routes\master\ai\proposals\index.html" "platform-level, not Roadside-only"

CheckText "apps\master-system\web\routes\master\ai\memory\index.html" "Master System Master AI Memory"
CheckText "apps\master-system\web\routes\master\ai\memory\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\ai\memory\index.html" "No memory writes are built in this slice"
CheckText "apps\master-system\web\routes\master\ai\memory\index.html" "platform-level, not Roadside-only"

CheckJsonText "apps\master-system\route-contracts\master-ai-route.json" '"route": "/master/ai"'
CheckJsonText "apps\master-system\route-contracts\master-ai-route.json" '"status": "placeholder_shell"'
CheckJsonText "apps\master-system\route-contracts\master-ai-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\master-ai-route.json" '"execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-ai-route.json" '"model_calls_enabled": false'

CheckJsonText "apps\master-system\route-contracts\master-ai-proposals-route.json" '"route": "/master/ai/proposals"'
CheckJsonText "apps\master-system\route-contracts\master-ai-proposals-route.json" '"status": "placeholder_shell"'
CheckJsonText "apps\master-system\route-contracts\master-ai-proposals-route.json" '"prompt_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-ai-proposals-route.json" '"code_generation_enabled": false'

CheckJsonText "apps\master-system\route-contracts\master-ai-memory-route.json" '"route": "/master/ai/memory"'
CheckJsonText "apps\master-system\route-contracts\master-ai-memory-route.json" '"status": "placeholder_shell"'
CheckJsonText "apps\master-system\route-contracts\master-ai-memory-route.json" '"memory_writes_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-ai-memory-route.json" '"learning_enabled": false'

CheckText "docs\architecture\master-ai-placeholder-routes.md" "/master/ai"
CheckText "docs\architecture\master-ai-placeholder-routes.md" "/master/ai/proposals"
CheckText "docs\architecture\master-ai-placeholder-routes.md" "/master/ai/memory"
CheckText "docs\architecture\master-ai-placeholder-routes.md" "No Master AI execution is built in this slice"
CheckText "docs\architecture\master-ai-placeholder-routes.md" "No memory writes are built in this slice"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p3-s6"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p4-s1"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p4-s2"'
CheckJsonText "full-roadmap.json" '"master_ai_route_contract": "apps/master-system/route-contracts/master-ai-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
