$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p2-s4 check"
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
  "apps\master-system\web\routes\master\migrations\index.html",
  "apps\master-system\web\routes\master\settings\index.html",
  "apps\master-system\web\routes\master\audit\index.html",
  "apps\master-system\route-contracts\migrations-route.json",
  "apps\master-system\route-contracts\settings-route.json",
  "apps\master-system\route-contracts\audit-route.json",
  "docs\architecture\migrations-settings-audit-pages.md",
  "docs\acceptance-tests\v010-p2-s4.md",
  "docs\progress\v010-p2-s4-evidence.md",
  "docs\dev-prompts\v010-p2-s4.md",
  "scripts\master_system_v010_p2_s4_check.cmd",
  "scripts\master_system_v010_p2_s4_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\migrations\index.html" "Master System Migrations"
CheckText "apps\master-system\web\routes\master\migrations\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\migrations\index.html" "No migration execution is built in this slice"

CheckText "apps\master-system\web\routes\master\settings\index.html" "Master System Settings"
CheckText "apps\master-system\web\routes\master\settings\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\settings\index.html" "No settings writes are built in this slice"
CheckText "apps\master-system\web\routes\master\settings\index.html" "Development and Live settings must stay separated"

CheckText "apps\master-system\web\routes\master\audit\index.html" "Master System Audit"
CheckText "apps\master-system\web\routes\master\audit\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\audit\index.html" "No audit runtime is built in this slice"
CheckText "apps\master-system\web\routes\master\audit\index.html" "must not be used to bypass Thor approval gates"

CheckJsonText "apps\master-system\route-contracts\migrations-route.json" '"route": "/master/migrations"'
CheckJsonText "apps\master-system\route-contracts\migrations-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\migrations-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\migrations-route.json" '"migration execution"'

CheckJsonText "apps\master-system\route-contracts\settings-route.json" '"route": "/master/settings"'
CheckJsonText "apps\master-system\route-contracts\settings-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\settings-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\settings-route.json" '"settings writes"'

CheckJsonText "apps\master-system\route-contracts\audit-route.json" '"route": "/master/audit"'
CheckJsonText "apps\master-system\route-contracts\audit-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\audit-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\audit-route.json" '"live audit logs"'

CheckText "docs\architecture\migrations-settings-audit-pages.md" "/master/migrations"
CheckText "docs\architecture\migrations-settings-audit-pages.md" "/master/settings"
CheckText "docs\architecture\migrations-settings-audit-pages.md" "/master/audit"
CheckText "docs\architecture\migrations-settings-audit-pages.md" "Development and Live settings must stay separated"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p2-s3"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p2-s4"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p2-s5"'
CheckJsonText "full-roadmap.json" '"migrations_route_contract": "apps/master-system/route-contracts/migrations-route.json"'
CheckJsonText "full-roadmap.json" '"settings_route_contract": "apps/master-system/route-contracts/settings-route.json"'
CheckJsonText "full-roadmap.json" '"audit_route_contract": "apps/master-system/route-contracts/audit-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
