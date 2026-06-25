$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p1-s4 check"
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

function CheckMissingPath($rel) {
  $path = Join-Path $RepoRoot $rel
  if (Test-Path $path) {
    Fail "$rel should not exist in this slice"
  } else {
    Pass "$rel not built in this slice"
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
  "apps\master-system\web\routes\master\dev\index.html",
  "apps\master-system\route-contracts\dev-route.json",
  "docs\architecture\dev-route-shell.md",
  "docs\acceptance-tests\v010-p1-s4.md",
  "docs\progress\v010-p1-s4-evidence.md",
  "docs\dev-prompts\v010-p1-s4.md",
  "scripts\master_system_v010_p1_s4_check.cmd",
  "scripts\master_system_v010_p1_s4_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\dev\index.html" "Master System Dev Console"
CheckText "apps\master-system\web\routes\master\dev\index.html" "Private owner/developer"
CheckText "apps\master-system\web\routes\master\dev\index.html" "Market Manager Platform"
CheckText "apps\master-system\web\routes\master\dev\index.html" "platform-level, not Roadside-only"
CheckText "apps\master-system\web\routes\master\dev\index.html" "v010-p1-s4 dev route shell only"
CheckText "apps\master-system\web\routes\master\dev\index.html" "silently changing code"
CheckText "apps\master-system\web\routes\master\dev\index.html" "bypassing Thor approval gates"
CheckText "docs\architecture\dev-route-shell.md" "The /master/dev route is the private Dev Console shell"
CheckText "docs\architecture\dev-route-shell.md" "The Dev Console shell is platform-level, not Roadside-only"
CheckText "apps\master-system\README.md" "v010-p1-s4 Dev Console Route Shell"
CheckText "scripts\master_system_v010_p1_s3_check.ps1" "CheckOptionalFuturePath"

CheckJsonText "apps\master-system\route-contracts\dev-route.json" '"route": "/master/dev"'
CheckJsonText "apps\master-system\route-contracts\dev-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\dev-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\dev-route.json" '"not_roadside_only": true'
CheckJsonText "apps\master-system\route-contracts\dev-route.json" '"parent_route": "/master"'
CheckJsonText "apps\master-system\route-contracts\dev-route.json" '"No self-approval in this slice"'

CheckMissingPath "apps\master-system\web\routes\master\ai\index.html"
CheckMissingPath "apps\master-system\web\routes\master\lab\index.html"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p1-s3"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p1-s4"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p1-s5"'
CheckJsonText "full-roadmap.json" '"dev_route_contract": "apps/master-system/route-contracts/dev-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host "RESULT: FAIL ($issues issue(s))"
  exit 1
}
