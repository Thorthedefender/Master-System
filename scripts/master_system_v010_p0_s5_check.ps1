$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p0-s5 check"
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

function CheckJsonFieldText($rel, $needle) {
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
  "docs\planning\missing-deferred-v0.2-plus.md",
  "docs\planning\missing-deferred-v0.2-plus.json",
  "docs\planning\deferred-item-template.md",
  "docs\planning\future-work-index.md",
  "docs\acceptance-tests\v010-p0-s5.md",
  "docs\progress\v010-p0-s5-evidence.md",
  "docs\dev-prompts\v010-p0-s5.md",
  "scripts\master_system_v010_p0_s5_check.cmd",
  "scripts\master_system_v010_p0_s5_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\planning\missing-deferred-v0.2-plus.md" "Deferred work must not be silently built early"
CheckText "docs\planning\missing-deferred-v0.2-plus.md" "Runtime push notifications are not built in v010-p0-s5"
CheckText "docs\planning\missing-deferred-v0.2-plus.md" "If the Master System goes down, Thor must know"
CheckText "docs\planning\missing-deferred-v0.2-plus.md" "Raspberry Pi 2 = master-edge-node-01"
CheckText "docs\planning\deferred-item-template.md" "owner_approval_required"
CheckText "docs\planning\future-work-index.md" "Future work must not be built early without Thor approval"
CheckText "docs\planning\README.md" "docs/planning/missing-deferred-v0.2-plus.json"
CheckText "docs\planning\deferred-tracker.md" "v010-p0-s5 Detailed Tracker"

CheckJsonFieldText "docs\planning\missing-deferred-v0.2-plus.json" '"slice": "v010-p0-s5"'
CheckJsonFieldText "docs\planning\missing-deferred-v0.2-plus.json" '"master_down"'
CheckJsonFieldText "docs\planning\missing-deferred-v0.2-plus.json" '"child_app_down"'
CheckJsonFieldText "docs\planning\missing-deferred-v0.2-plus.json" '"master-edge-node-01"'
CheckJsonFieldText "docs\planning\missing-deferred-v0.2-plus.json" '"owner_approval_required": true'

CheckText "full-roadmap.json" '"last_approved_slice": "v010-p0-s4"'
CheckText "full-roadmap.json" '"current_slice": "v010-p0-s5"'
CheckText "full-roadmap.json" '"next_slice": "v010-p0-s6"'
CheckText "full-roadmap.json" '"missing_deferred_v0_2_plus_json": "docs/planning/missing-deferred-v0.2-plus.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host "RESULT: FAIL ($issues issue(s))"
  exit 1
}
