$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p5-s2 check"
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
  "apps\master-system\api\routes\master\status\response.json",
  "apps\master-system\route-contracts\master-status-api-route.json",
  "docs\api\master-status-placeholder.md",
  "docs\architecture\api-placeholder-layer.md",
  "docs\acceptance-tests\v010-p5-s2.md",
  "docs\progress\v010-p5-s2-evidence.md",
  "docs\dev-prompts\v010-p5-s2.md",
  "scripts\master_system_v010_p5_s2_check.cmd",
  "scripts\master_system_v010_p5_s2_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckJsonText "apps\master-system\api\routes\master\status\response.json" '"route": "/master/status"'
CheckJsonText "apps\master-system\api\routes\master\status\response.json" '"status": "placeholder_only"'
CheckJsonText "apps\master-system\api\routes\master\status\response.json" '"master_status": "placeholder_not_live"'
CheckJsonText "apps\master-system\api\routes\master\status\response.json" '"runtime_implemented": false'
CheckJsonText "apps\master-system\api\routes\master\status\response.json" '"api_server_implemented": false'
CheckJsonText "apps\master-system\api\routes\master\status\response.json" '"No runtime server is built in this slice."'
CheckJsonText "apps\master-system\api\routes\master\status\response.json" '"No live Master System status checks are built in this slice."'

CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"route": "/master/status"'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"status": "placeholder_contract"'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"method": "GET"'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"path": "/master/status"'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"planned_status_code": 200'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"runtime_implemented": false'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"api_server_implemented": false'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"listener_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"live_master_status_checks_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"live_environment_status_checks_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"monitoring_runtime_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"alerts_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"database_reads_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"database_writes_enabled": false'
CheckJsonText "apps\master-system\route-contracts\master-status-api-route.json" '"automation_enabled": false'

CheckText "docs\api\master-status-placeholder.md" "GET /master/status"
CheckText "docs\api\master-status-placeholder.md" "No runtime server is built in this slice"
CheckText "docs\api\master-status-placeholder.md" "No API listener is built in this slice"
CheckText "docs\api\master-status-placeholder.md" "No live Master System status checks are built in this slice"
CheckText "docs\architecture\api-placeholder-layer.md" "v010-p5-s2 /master/status API Placeholder"
CheckText "apps\master-system\README.md" "v010-p5-s2 /master/status API Placeholder"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p5-s1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p5-s2"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p5-s3"'
CheckJsonText "full-roadmap.json" '"current_phase": "v010-p5"'
CheckJsonText "full-roadmap.json" '"master_status_api_route_contract": "apps/master-system/route-contracts/master-status-api-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
