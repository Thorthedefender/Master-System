$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p0-s3 check"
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
  "docs\architecture\README.md",
  "docs\releases\README.md",
  "docs\migrations\README.md",
  "docs\acceptance-tests\README.md",
  "docs\dev-prompts\README.md",
  "docs\ai\README.md",
  "docs\planning\README.md",
  "docs\progress\README.md",
  "docs\documentation-index.md",
  "docs\planning\deferred-tracker.md",
  "docs\releases\v0.1.0-notes.md",
  "docs\dev-prompts\v010-p0-s3.md",
  "docs\acceptance-tests\v010-p0-s3.md",
  "docs\progress\v010-p0-s3-evidence.md"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\documentation-index.md" "Master System documentation is private owner/developer documentation"
CheckText "docs\documentation-index.md" "platform-level, not Roadside-only"
CheckText "docs\documentation-index.md" "Raspberry Pi 2 / master-edge-node-01"
CheckText "docs\planning\deferred-tracker.md" "Deferred work must not be silently built early"
CheckText "docs\releases\v0.1.0-notes.md" "v010-p0-s1"
CheckText "docs\releases\v0.1.0-notes.md" "v010-p0-s2"
CheckText "docs\releases\v0.1.0-notes.md" "v010-p0-s3"
CheckText "README.md" "docs/documentation-index.md"
CheckText "full-roadmap.json" '"last_approved_slice": "v010-p0-s2"'
CheckText "full-roadmap.json" '"current_slice": "v010-p0-s3"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host "RESULT: FAIL ($issues issue(s))"
  exit 1
}
