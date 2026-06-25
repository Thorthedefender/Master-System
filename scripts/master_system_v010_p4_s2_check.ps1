$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p4-s2 check"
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
  "apps\master-system\web\routes\master\lab\index.html",
  "apps\master-system\web\routes\master\lab\tests\index.html",
  "apps\master-system\web\routes\master\lab\results\index.html",
  "apps\master-system\route-contracts\lab-ai-route.json",
  "apps\master-system\route-contracts\lab-ai-tests-route.json",
  "apps\master-system\route-contracts\lab-ai-results-route.json",
  "docs\architecture\lab-ai-placeholder-routes.md",
  "docs\acceptance-tests\v010-p4-s2.md",
  "docs\progress\v010-p4-s2-evidence.md",
  "docs\dev-prompts\v010-p4-s2.md",
  "scripts\master_system_v010_p4_s2_check.cmd",
  "scripts\master_system_v010_p4_s2_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\lab\index.html" "Master System Lab AI"
CheckText "apps\master-system\web\routes\master\lab\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\lab\index.html" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"
CheckText "apps\master-system\web\routes\master\lab\index.html" "No Lab AI execution is built in this slice"
CheckText "apps\master-system\web\routes\master\lab\index.html" "No model calls are built in this slice"

CheckText "apps\master-system\web\routes\master\lab\tests\index.html" "Master System Lab AI Tests"
CheckText "apps\master-system\web\routes\master\lab\tests\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\lab\tests\index.html" "No test execution is built in this slice"
CheckText "apps\master-system\web\routes\master\lab\tests\index.html" "platform-level, not Roadside-only"

CheckText "apps\master-system\web\routes\master\lab\results\index.html" "Master System Lab AI Results"
CheckText "apps\master-system\web\routes\master\lab\results\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\lab\results\index.html" "No result ingestion is built in this slice"
CheckText "apps\master-system\web\routes\master\lab\results\index.html" "No approval decisions are built in this slice"

CheckJsonText "apps\master-system\route-contracts\lab-ai-route.json" '"route": "/master/lab"'
CheckJsonText "apps\master-system\route-contracts\lab-ai-route.json" '"status": "placeholder_shell"'
CheckJsonText "apps\master-system\route-contracts\lab-ai-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\lab-ai-route.json" '"execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-route.json" '"test_execution_enabled": false'

CheckJsonText "apps\master-system\route-contracts\lab-ai-tests-route.json" '"route": "/master/lab/tests"'
CheckJsonText "apps\master-system\route-contracts\lab-ai-tests-route.json" '"status": "placeholder_shell"'
CheckJsonText "apps\master-system\route-contracts\lab-ai-tests-route.json" '"sandbox_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-tests-route.json" '"code_execution_enabled": false'

CheckJsonText "apps\master-system\route-contracts\lab-ai-results-route.json" '"route": "/master/lab/results"'
CheckJsonText "apps\master-system\route-contracts\lab-ai-results-route.json" '"status": "placeholder_shell"'
CheckJsonText "apps\master-system\route-contracts\lab-ai-results-route.json" '"result_ingestion_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-results-route.json" '"approval_decisions_enabled": false'

CheckText "docs\architecture\lab-ai-placeholder-routes.md" "/master/lab"
CheckText "docs\architecture\lab-ai-placeholder-routes.md" "/master/lab/tests"
CheckText "docs\architecture\lab-ai-placeholder-routes.md" "/master/lab/results"
CheckText "docs\architecture\lab-ai-placeholder-routes.md" "No Lab AI execution is built in this slice"
CheckText "docs\architecture\lab-ai-placeholder-routes.md" "No test execution is built in this slice"
CheckText "docs\architecture\lab-ai-placeholder-routes.md" "No result ingestion is built in this slice"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p4-s1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p4-s2"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p4-s3"'
CheckJsonText "full-roadmap.json" '"lab_ai_route_contract": "apps/master-system/route-contracts/lab-ai-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
