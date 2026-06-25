$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p1-s3 check"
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

function CheckOptionalFuturePath($rel) {
  $path = Join-Path $RepoRoot $rel
  if (Test-Path $path) {
    Pass "$rel exists in a later approved slice"
  } else {
    Pass "$rel not built yet"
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
  "apps\master-system\web\routes\master\control\index.html",
  "apps\master-system\route-contracts\control-route.json",
  "docs\architecture\control-route-shell.md",
  "docs\acceptance-tests\v010-p1-s3.md",
  "docs\progress\v010-p1-s3-evidence.md",
  "docs\dev-prompts\v010-p1-s3.md",
  "scripts\master_system_v010_p1_s3_check.cmd",
  "scripts\master_system_v010_p1_s3_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\control\index.html" "Master System Control"
CheckText "apps\master-system\web\routes\master\control\index.html" "Private owner/developer"
CheckText "apps\master-system\web\routes\master\control\index.html" "Market Manager Platform"
CheckText "apps\master-system\web\routes\master\control\index.html" "platform-level, not Roadside-only"
CheckText "apps\master-system\web\routes\master\control\index.html" "v010-p1-s3 control route shell only"
CheckText "apps\master-system\web\routes\master\control\index.html" "Dangerous automation remains disabled, stubbed, or approval-gated"
CheckText "docs\architecture\control-route-shell.md" "The /master/control route is the private control shell"
CheckText "docs\architecture\control-route-shell.md" "The control shell is platform-level, not Roadside-only"
CheckText "apps\master-system\README.md" "v010-p1-s3 Control Route Shell"
CheckText "scripts\master_system_v010_p1_s2_check.ps1" "CheckOptionalFuturePath"

CheckJsonText "apps\master-system\route-contracts\control-route.json" '"route": "/master/control"'
CheckJsonText "apps\master-system\route-contracts\control-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\control-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\control-route.json" '"not_roadside_only": true'
CheckJsonText "apps\master-system\route-contracts\control-route.json" '"parent_route": "/master"'
CheckJsonText "apps\master-system\route-contracts\control-route.json" '"No real controls in this slice"'

CheckOptionalFuturePath "apps\master-system\web\routes\master\dev\index.html"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p1-s2"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p1-s3"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p1-s4"'
CheckJsonText "full-roadmap.json" '"control_route_contract": "apps/master-system/route-contracts/control-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host "RESULT: FAIL ($issues issue(s))"
  exit 1
}
