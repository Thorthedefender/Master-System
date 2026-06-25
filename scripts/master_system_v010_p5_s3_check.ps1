$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p5-s3 check"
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
  "apps\master-system\api\routes\master\console\response.json",
  "apps\master-system\api\routes\master\console\status\response.json",
  "apps\master-system\api\routes\master\console\actions\response.json",
  "apps\master-system\route-contracts\master-console-api-routes.json",
  "docs\api\master-console-placeholder-routes.md",
  "docs\architecture\api-placeholder-layer.md",
  "docs\acceptance-tests\v010-p5-s3.md",
  "docs\progress\v010-p5-s3-evidence.md",
  "docs\dev-prompts\v010-p5-s3.md",
  "scripts\master_system_v010_p5_s3_check.cmd",
  "scripts\master_system_v010_p5_s3_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckJsonText "apps\master-system\api\routes\master\console\response.json" '"route": "/master/console"'
CheckJsonText "apps\master-system\api\routes\master\console\response.json" '"status": "placeholder_only"'
CheckJsonText "apps\master-system\api\routes\master\console\response.json" '"controls_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\console\response.json" '"actions_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\console\response.json" '"runtime_implemented": false'

CheckJsonText "apps\master-system\api\routes\master\console\status\response.json" '"route": "/master/console/status"'
CheckJsonText "apps\master-system\api\routes\master\console\status\response.json" '"live_status_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\console\status\response.json" '"No live Master Console data is built in this slice."'

CheckJsonText "apps\master-system\api\routes\master\console\actions\response.json" '"route": "/master/console/actions"'
CheckJsonText "apps\master-system\api\routes\master\console\actions\response.json" '"actions_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\console\actions\response.json" '"write_actions_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\console\actions\response.json" '"control_actions_enabled": false'
CheckJsonText "apps\master-system\api\routes\master\console\actions\response.json" '"No control actions are built in this slice."'

CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"status": "placeholder_contract"'
CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"path": "/master/console"'
CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"path": "/master/console/status"'
CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"path": "/master/console/actions"'
CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"runtime_implemented": false'
CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"api_server_implemented": false'
CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"live_master_console_data_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"control_actions_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"write_actions_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"monitoring_runtime_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"alerts_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"database_reads_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"database_writes_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-console-api-routes.json" '"automation_enabled": false'

CheckText "docs\api\master-console-placeholder-routes.md" "GET /master/console"
CheckText "docs\api\master-console-placeholder-routes.md" "GET /master/console/status"
CheckText "docs\api\master-console-placeholder-routes.md" "GET /master/console/actions"
CheckText "docs\api\master-console-placeholder-routes.md" "No live Master Console data is built in this slice"
CheckText "docs\api\master-console-placeholder-routes.md" "No control actions are built in this slice"
CheckText "docs\architecture\api-placeholder-layer.md" "v010-p5-s3 Master Console Placeholder API Routes"
CheckText "apps\master-system\README.md" "v010-p5-s3 Master Console Placeholder API Routes"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p5-s2"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p5-s3"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p5-s4"'
CheckJsonText "full-roadmap.json" '"current_phase": "v010-p5"'
CheckJsonText "full-roadmap.json" '"master_console_api_route_contract": "apps/master-system/route-contracts/master-console-api-routes.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
