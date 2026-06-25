$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p5-s1 check"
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
  "apps\master-system\api\routes\health\response.json",
  "apps\master-system\route-contracts\health-api-route.json",
  "docs\api\health-placeholder.md",
  "docs\architecture\api-placeholder-layer.md",
  "docs\acceptance-tests\v010-p5-s1.md",
  "docs\progress\v010-p5-s1-evidence.md",
  "docs\dev-prompts\v010-p5-s1.md",
  "scripts\master_system_v010_p5_s1_check.cmd",
  "scripts\master_system_v010_p5_s1_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckJsonText "apps\master-system\api\routes\health\response.json" '"route": "/health"'
CheckJsonText "apps\master-system\api\routes\health\response.json" '"status": "placeholder_only"'
CheckJsonText "apps\master-system\api\routes\health\response.json" '"service": "master-system"'
CheckJsonText "apps\master-system\api\routes\health\response.json" '"runtime_implemented": false'
CheckJsonText "apps\master-system\api\routes\health\response.json" '"api_server_implemented": false'
CheckJsonText "apps\master-system\api\routes\health\response.json" '"No runtime server is built in this slice."'
CheckJsonText "apps\master-system\api\routes\health\response.json" '"No live health checks are built in this slice."'

CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"route": "/health"'
CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"status": "placeholder_contract"'
CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"method": "GET"'
CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"path": "/health"'
CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"planned_status_code": 200'
CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"runtime_implemented": false'
CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"api_server_implemented": false'
CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"listener_enabled": false'
CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"live_health_checks_enabled": false'
CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"monitoring_runtime_enabled": false'
CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"alerts_enabled": false'
CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"database_reads_enabled": false'
CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"database_writes_enabled": false'
CheckJsonText "apps\master-system\route-contracts\health-api-route.json" '"automation_enabled": false'

CheckText "docs\api\health-placeholder.md" "GET /health"
CheckText "docs\api\health-placeholder.md" "No runtime server is built in this slice"
CheckText "docs\api\health-placeholder.md" "No API listener is built in this slice"
CheckText "docs\api\health-placeholder.md" "No live health checks are built in this slice"
CheckText "docs\architecture\api-placeholder-layer.md" "Phase 5 begins the Master System API Placeholder Layer"
CheckText "docs\architecture\api-placeholder-layer.md" "Phase 4 is not extended"
CheckText "apps\master-system\README.md" "v010-p5-s1 /health API Placeholder"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p4-s9-fix1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p5-s1"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p5-s2"'
CheckJsonText "full-roadmap.json" '"current_phase": "v010-p5"'
CheckJsonText "full-roadmap.json" '"health_api_route_contract": "apps/master-system/route-contracts/health-api-route.json"'
CheckJsonText "full-roadmap.json" '"phase_4_extended": false'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
