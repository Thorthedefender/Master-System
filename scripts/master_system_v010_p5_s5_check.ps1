$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p5-s5 check"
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
  "apps\master-system\api\routes\master\ai\response.json",
  "apps\master-system\api\routes\master\ai\status\response.json",
  "apps\master-system\api\routes\master\lab\response.json",
  "apps\master-system\api\routes\master\lab\status\response.json",
  "apps\master-system\api\routes\master\edge\response.json",
  "apps\master-system\api\routes\master\edge\status\response.json",
  "apps\master-system\route-contracts\ai-lab-edge-api-routes.json",
  "docs\api\ai-lab-edge-placeholder-routes.md",
  "docs\architecture\api-placeholder-layer.md",
  "docs\acceptance-tests\v010-p5-s5.md",
  "docs\progress\v010-p5-s5-evidence.md",
  "docs\dev-prompts\v010-p5-s5.md",
  "scripts\master_system_v010_p5_s5_check.cmd",
  "scripts\master_system_v010_p5_s5_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckJsonText "apps\master-system\api\routes\master\ai\response.json" '"route": "/master/ai"'
CheckJsonText "apps\master-system\api\routes\master\ai\response.json" '"ai_execution_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\ai\response.json" '"model_calls_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\ai\response.json" '"prompt_execution_enabled": false'

CheckJsonText "apps\master-system\api\routes\master\ai\status\response.json" '"route": "/master/ai/status"'
CheckJsonText "apps\master-system\api\routes\master\ai\status\response.json" '"model_calls_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\ai\status\response.json" '"No model calls are built in this slice."'

CheckJsonText "apps\master-system\api\routes\master\lab\response.json" '"route": "/master/lab"'
CheckJsonText "apps\master-system\api\routes\master\lab\response.json" '"lab_ai_execution_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\lab\response.json" '"test_execution_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\lab\response.json" '"sandbox_execution_enabled": false'

CheckJsonText "apps\master-system\api\routes\master\lab\status\response.json" '"route": "/master/lab/status"'
CheckJsonText "apps\master-system\api\routes\master\lab\status\response.json" '"result_ingestion_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\lab\status\response.json" '"No Lab AI execution is built in this slice."'

CheckJsonText "apps\master-system\api\routes\master\edge\response.json" '"route": "/master/edge"'
CheckJsonText "apps\master-system\api\routes\master\edge\response.json" '"watchdog_checks_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\edge\response.json" '"edge_node_polling_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\edge\response.json" '"pi_watchdog_polling_enabled": false'

CheckJsonText "apps\master-system\api\routes\master\edge\status\response.json" '"route": "/master/edge/status"'
CheckJsonText "apps\master-system\api\routes\master\edge\status\response.json" '"watchdog_checks_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\edge\status\response.json" '"alerts_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\edge\status\response.json" '"No edge watchdog checks are built in this slice."'

CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"status": "placeholder_contract"'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"path": "/master/ai"'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"path": "/master/lab"'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"path": "/master/edge"'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"runtime_implemented": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"api_server_implemented": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"ai_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"lab_ai_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"model_calls_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"prompt_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"test_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"edge_watchdog_checks_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"monitoring_runtime_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"database_reads_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"database_writes_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"automation_enabled": false'

CheckText "docs\api\ai-lab-edge-placeholder-routes.md" "GET /master/ai"
CheckText "docs\api\ai-lab-edge-placeholder-routes.md" "GET /master/lab"
CheckText "docs\api\ai-lab-edge-placeholder-routes.md" "GET /master/edge"
CheckText "docs\api\ai-lab-edge-placeholder-routes.md" "No AI execution is built in this slice"
CheckText "docs\api\ai-lab-edge-placeholder-routes.md" "No edge watchdog checks are built in this slice"
CheckText "docs\architecture\api-placeholder-layer.md" "v010-p5-s5 AI/Lab/Edge Placeholder API Routes"
CheckText "apps\master-system\README.md" "v010-p5-s5 AI/Lab/Edge Placeholder API Routes"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p5-s4"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p5-s5"'
CheckJsonText "full-roadmap.json" '"next_slice": "OWNER_DECISION_REQUIRED"'
CheckJsonText "full-roadmap.json" '"current_phase": "v010-p5"'
CheckJsonText "full-roadmap.json" '"ai_lab_edge_api_route_contract": "apps/master-system/route-contracts/ai-lab-edge-api-routes.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
