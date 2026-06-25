$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p3-s1 check"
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
  "apps\master-system\web\routes\master\dev\index.html",
  "apps\master-system\route-contracts\dev-route.json",
  "docs\architecture\dev-console-landing-page.md",
  "docs\acceptance-tests\v010-p3-s1.md",
  "docs\progress\v010-p3-s1-evidence.md",
  "docs\dev-prompts\v010-p3-s1.md",
  "scripts\master_system_v010_p3_s1_check.cmd",
  "scripts\master_system_v010_p3_s1_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\dev\index.html" "Master System Dev Console"
CheckText "apps\master-system\web\routes\master\dev\index.html" "Dev Console landing page"
CheckText "apps\master-system\web\routes\master\dev\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\dev\index.html" "platform-level, not Roadside-only"
CheckText "apps\master-system\web\routes\master\dev\index.html" "No live Dev Console tracking is built in this slice"
CheckText "apps\master-system\web\routes\master\dev\index.html" "must not silently change code"
CheckText "apps\master-system\web\routes\master\dev\index.html" "approve itself"

CheckJsonText "apps\master-system\route-contracts\dev-route.json" '"page_role": "dev_console_landing"'
CheckJsonText "apps\master-system\route-contracts\dev-route.json" '"status": "shell"'
CheckJsonText "apps\master-system\route-contracts\dev-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\dev-route.json" '"not_roadside_only": true'
CheckJsonText "apps\master-system\route-contracts\dev-route.json" '"Dev Console must not silently change code"'
CheckJsonText "apps\master-system\route-contracts\dev-route.json" '"AI execution"'

CheckText "docs\architecture\dev-console-landing-page.md" "/master/dev"
CheckText "docs\architecture\dev-console-landing-page.md" "The Dev Console landing page is platform-level, not Roadside-only"
CheckText "docs\architecture\dev-console-landing-page.md" "Master AI execution"
CheckText "docs\architecture\dev-console-landing-page.md" "Lab AI execution"
CheckText "docs\architecture\dev-route-shell.md" "v010-p3-s1 Dev Console Landing Page"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p2-s6"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p3-s1"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p3-s2"'
CheckJsonText "full-roadmap.json" '"dev_console_landing_shell": "apps/master-system/web/routes/master/dev/index.html"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
