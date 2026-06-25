$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p2-s5 check"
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
  "apps\master-system\route-contracts\push-updates-policy.json",
  "docs\architecture\push-updates-disabled.md",
  "docs\acceptance-tests\v010-p2-s5.md",
  "docs\progress\v010-p2-s5-evidence.md",
  "docs\dev-prompts\v010-p2-s5.md",
  "scripts\master_system_v010_p2_s5_check.cmd",
  "scripts\master_system_v010_p2_s5_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\updates\index.html" "Push updates are disabled and planned only"
CheckText "apps\master-system\web\routes\master\updates\index.html" "No push update execution is built in this slice"
CheckText "apps\master-system\web\routes\master\updates\index.html" "No repo writes are built"
CheckText "apps\master-system\web\routes\master\updates\index.html" "No deployment automation is built"

CheckText "apps\master-system\web\routes\master\releases\index.html" "Push updates are disabled and planned only"
CheckText "apps\master-system\web\routes\master\releases\index.html" "No push update execution is built in this slice"
CheckText "apps\master-system\web\routes\master\releases\index.html" "No repo writes are built"
CheckText "apps\master-system\web\routes\master\releases\index.html" "No deployment automation is built"

CheckJsonText "apps\master-system\route-contracts\push-updates-policy.json" '"status": "disabled_planned_only"'
CheckJsonText "apps\master-system\route-contracts\push-updates-policy.json" '"push_updates_enabled": false'
CheckJsonText "apps\master-system\route-contracts\push-updates-policy.json" '"push_update_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\push-updates-policy.json" '"automatic_deployments_enabled": false'
CheckJsonText "apps\master-system\route-contracts\push-updates-policy.json" '"repo_writes_enabled": false'
CheckJsonText "apps\master-system\route-contracts\push-updates-policy.json" '"self_approval_enabled": false'

CheckJsonText "apps\master-system\route-contracts\updates-route.json" '"push_updates"'
CheckJsonText "apps\master-system\route-contracts\updates-route.json" '"status": "disabled_planned_only"'
CheckJsonText "apps\master-system\route-contracts\updates-route.json" '"repo_writes_enabled": false'

CheckJsonText "apps\master-system\route-contracts\releases-route.json" '"push_updates"'
CheckJsonText "apps\master-system\route-contracts\releases-route.json" '"status": "disabled_planned_only"'
CheckJsonText "apps\master-system\route-contracts\releases-route.json" '"repo_writes_enabled": false'

CheckText "docs\architecture\push-updates-disabled.md" "Push updates are disabled and planned only"
CheckText "docs\architecture\push-updates-disabled.md" "It must not silently execute updates"
CheckText "docs\architecture\push-updates-disabled.md" "It must not approve itself"
CheckText "docs\architecture\updates-releases-pages.md" "v010-p2-s5 Push Update Boundary"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p2-s4"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p2-s5"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p2-s6"'
CheckJsonText "full-roadmap.json" '"push_updates_policy": "apps/master-system/route-contracts/push-updates-policy.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
