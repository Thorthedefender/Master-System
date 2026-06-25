$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p0-s2 check"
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
  "apps\master-system",
  "apps\roadside-market-manager",
  "apps\future-vendor-portal",
  "apps\future-supplier-portal",
  "apps\future-customer-app",
  "services\api",
  "services\jobs",
  "services\backups",
  "services\sync",
  "services\ai-master-future",
  "services\ai-lab-future",
  "packages\shared-types",
  "packages\shared-config",
  "packages\shared-db",
  "packages\shared-ui",
  "packages\shared-auth",
  "deploy\local",
  "deploy\docker",
  "deploy\linux-server",
  "deploy\cloud-future",
  "docs\architecture\repo-structure.md",
  "docs\acceptance-tests\v010-p0-s2.md",
  "docs\progress\v010-p0-s2-evidence.md"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "docs\architecture\repo-structure.md" "The Master System is Thor's private owner/developer command system for the entire Market Manager Platform"
CheckText "docs\architecture\repo-structure.md" "Roadside Market Manager is the first app controlled by it"
CheckText "docs\architecture\repo-structure.md" "Future apps must start at their own independent version baselines"
CheckText "docs\architecture\repo-structure.md" "Development = build/test"
CheckText "docs\architecture\repo-structure.md" "Live = operate/control"
CheckText "docs\architecture\repo-structure.md" "The Master System must not become web-only"
CheckText "docs\architecture\repo-structure.md" "Development AI must be toggleable off"
CheckText "docs\architecture\repo-structure.md" "Raspberry Pi 2 / master-edge-node-01"
CheckText "README.md" "## Repository Structure"
CheckText "full-roadmap.json" '"last_approved_slice": "v010-p0-s1"'
CheckText "full-roadmap.json" '"current_slice": "v010-p0-s2"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host "RESULT: FAIL ($issues issue(s))"
  exit 1
}
