$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p3-s2 check"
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
  "apps\master-system\web\routes\master\dev\focus\index.html",
  "apps\master-system\web\routes\master\dev\cycles\index.html",
  "apps\master-system\web\routes\master\dev\modules\index.html",
  "apps\master-system\route-contracts\focus-route.json",
  "apps\master-system\route-contracts\cycles-route.json",
  "apps\master-system\route-contracts\modules-route.json",
  "docs\architecture\dev-console-focus-cycles-modules-pages.md",
  "docs\acceptance-tests\v010-p3-s2.md",
  "docs\progress\v010-p3-s2-evidence.md",
  "docs\dev-prompts\v010-p3-s2.md",
  "scripts\master_system_v010_p3_s2_check.cmd",
  "scripts\master_system_v010_p3_s2_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\dev\focus\index.html" "Master System Dev Focus"
CheckText "apps\master-system\web\routes\master\dev\focus\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\dev\focus\index.html" "No live focus tracking is built in this slice"
CheckText "apps\master-system\web\routes\master\dev\focus\index.html" "platform-level, not Roadside-only"

CheckText "apps\master-system\web\routes\master\dev\cycles\index.html" "Master System Dev Cycles"
CheckText "apps\master-system\web\routes\master\dev\cycles\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\dev\cycles\index.html" "No live cycle tracking is built in this slice"
CheckText "apps\master-system\web\routes\master\dev\cycles\index.html" "self-approval"

CheckText "apps\master-system\web\routes\master\dev\modules\index.html" "Master System Dev Modules"
CheckText "apps\master-system\web\routes\master\dev\modules\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\dev\modules\index.html" "No live module registry is built in this slice"
CheckText "apps\master-system\web\routes\master\dev\modules\index.html" "platform-level, not Roadside-only"

CheckJsonText "apps\master-system\route-contracts\focus-route.json" '"route": "/master/dev/focus"'
CheckJsonText "apps\master-system\route-contracts\focus-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\focus-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\focus-route.json" '"live focus tracking"'

CheckJsonText "apps\master-system\route-contracts\cycles-route.json" '"route": "/master/dev/cycles"'
CheckJsonText "apps\master-system\route-contracts\cycles-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\cycles-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\cycles-route.json" '"self-approval"'

CheckJsonText "apps\master-system\route-contracts\modules-route.json" '"route": "/master/dev/modules"'
CheckJsonText "apps\master-system\route-contracts\modules-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\modules-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\modules-route.json" '"live module registry"'

CheckText "docs\architecture\dev-console-focus-cycles-modules-pages.md" "/master/dev/focus"
CheckText "docs\architecture\dev-console-focus-cycles-modules-pages.md" "/master/dev/cycles"
CheckText "docs\architecture\dev-console-focus-cycles-modules-pages.md" "/master/dev/modules"
CheckText "docs\architecture\dev-console-focus-cycles-modules-pages.md" "No live focus tracking is built in this slice"
CheckText "docs\architecture\dev-console-focus-cycles-modules-pages.md" "No live cycle tracking is built in this slice"
CheckText "docs\architecture\dev-console-focus-cycles-modules-pages.md" "No live module registry is built in this slice"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p3-s1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p3-s2"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p3-s3"'
CheckJsonText "full-roadmap.json" '"dev_focus_route_contract": "apps/master-system/route-contracts/focus-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
