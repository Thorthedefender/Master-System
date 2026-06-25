$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p5-s4 check"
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
  "apps\master-system\api\routes\master\dev\response.json",
  "apps\master-system\api\routes\master\dev\status\response.json",
  "apps\master-system\api\routes\master\dev\roadmap\response.json",
  "apps\master-system\api\routes\master\dev\evidence\response.json",
  "apps\master-system\route-contracts\dev-console-api-routes.json",
  "docs\api\dev-console-placeholder-routes.md",
  "docs\architecture\api-placeholder-layer.md",
  "docs\acceptance-tests\v010-p5-s4.md",
  "docs\progress\v010-p5-s4-evidence.md",
  "docs\dev-prompts\v010-p5-s4.md",
  "scripts\master_system_v010_p5_s4_check.cmd",
  "scripts\master_system_v010_p5_s4_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckJsonText "apps\master-system\api\routes\master\dev\response.json" '"route": "/master/dev"'
CheckJsonText "apps\master-system\api\routes\master\dev\response.json" '"status": "placeholder_only"'
CheckJsonText "apps\master-system\api\routes\master\dev\response.json" '"live_tracking_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\dev\response.json" '"write_actions_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\dev\response.json" '"runtime_implemented": false'

CheckJsonText "apps\master-system\api\routes\master\dev\status\response.json" '"route": "/master/dev/status"'
CheckJsonText "apps\master-system\api\routes\master\dev\status\response.json" '"live_status_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\dev\status\response.json" '"No live Dev Console data is built in this slice."'

CheckJsonText "apps\master-system\api\routes\master\dev\roadmap\response.json" '"route": "/master/dev/roadmap"'
CheckJsonText "apps\master-system\api\routes\master\dev\roadmap\response.json" '"live_roadmap_tracking_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\dev\roadmap\response.json" '"roadmap_mutation_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\dev\roadmap\response.json" '"No live roadmap tracking is built in this slice."'

CheckJsonText "apps\master-system\api\routes\master\dev\evidence\response.json" '"route": "/master/dev/evidence"'
CheckJsonText "apps\master-system\api\routes\master\dev\evidence\response.json" '"evidence_ingestion_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\dev\evidence\response.json" '"artifact_syncing_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\dev\evidence\response.json" '"No evidence ingestion is built in this slice."'

CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"status": "placeholder_contract"'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"path": "/master/dev"'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"path": "/master/dev/status"'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"path": "/master/dev/roadmap"'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"path": "/master/dev/evidence"'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"runtime_implemented": false'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"api_server_implemented": false'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"live_dev_console_data_enabled": false'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"live_roadmap_tracking_enabled": false'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"issue_syncing_enabled": false'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"evidence_ingestion_enabled": false'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"prompt_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"database_reads_enabled": false'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"database_writes_enabled": false'
CheckJsonText "apps\master-system\route-contracts\dev-console-api-routes.json" '"automation_enabled": false'

CheckText "docs\api\dev-console-placeholder-routes.md" "GET /master/dev"
CheckText "docs\api\dev-console-placeholder-routes.md" "GET /master/dev/status"
CheckText "docs\api\dev-console-placeholder-routes.md" "GET /master/dev/roadmap"
CheckText "docs\api\dev-console-placeholder-routes.md" "GET /master/dev/evidence"
CheckText "docs\api\dev-console-placeholder-routes.md" "No live Dev Console data is built in this slice"
CheckText "docs\api\dev-console-placeholder-routes.md" "No live roadmap tracking is built in this slice"
CheckText "docs\api\dev-console-placeholder-routes.md" "No evidence ingestion is built in this slice"
CheckText "docs\architecture\api-placeholder-layer.md" "v010-p5-s4 Dev Console Placeholder API Routes"
CheckText "apps\master-system\README.md" "v010-p5-s4 Dev Console Placeholder API Routes"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p5-s3"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p5-s4"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p5-s5"'
CheckJsonText "full-roadmap.json" '"current_phase": "v010-p5"'
CheckJsonText "full-roadmap.json" '"dev_console_api_route_contract": "apps/master-system/route-contracts/dev-console-api-routes.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
