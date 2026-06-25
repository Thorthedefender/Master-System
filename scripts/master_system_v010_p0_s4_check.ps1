$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p0-s4 check"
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

$requiredPaths = @(
  "docs\planning\roadmap-index.md",
  "docs\planning\versioning-rules.md",
  "docs\planning\approval-gates.md",
  "docs\planning\missing-deferred-v0.2-plus.md",
  "docs\planning\linear-development.md",
  "docs\acceptance-tests\v010-p0-s4.md",
  "docs\progress\v010-p0-s4-evidence.md",
  "docs\dev-prompts\v010-p0-s4.md",
  "scripts\master_system_v010_p0_s4_check.cmd",
  "scripts\master_system_v010_p0_s4_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\planning\roadmap-index.md" "full-roadmap.md"
CheckText "docs\planning\roadmap-index.md" "full-roadmap.json"
CheckText "docs\planning\roadmap-index.md" "Current slice: v010-p0-s4"
CheckText "docs\planning\versioning-rules.md" "Only the next approved slice may be worked"
CheckText "docs\planning\approval-gates.md" "APPROVED: <slice-id>"
CheckText "docs\planning\approval-gates.md" "No Silent Advance Rule"
CheckText "docs\planning\missing-deferred-v0.2-plus.md" "Runtime push notifications are not built in v010-p0-s4"
CheckText "docs\planning\missing-deferred-v0.2-plus.md" "Raspberry Pi 2 / master-edge-node-01"
CheckText "docs\planning\linear-development.md" "One slice at a time"
CheckText "docs\planning\deferred-tracker.md" "docs/planning/missing-deferred-v0.2-plus.md"
CheckText "docs\planning\README.md" "docs/planning/roadmap-index.md"
CheckText "full-roadmap.md" "Current Linear Development Progress"
CheckText "full-roadmap.json" '"last_approved_slice": "v010-p0-s3"'
CheckText "full-roadmap.json" '"current_slice": "v010-p0-s4"'
CheckText "full-roadmap.json" '"next_slice": "v010-p0-s5"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host "RESULT: FAIL ($issues issue(s))"
  exit 1
}
