$ErrorActionPreference = "Stop"

Write-Host "Master System active slice check"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Write-Host "Repo root: repository root resolved from scripts directory"
Write-Host "Active slice: v014-p1-s9"
Write-Host "Last approved slice: v014-p1-s8"
Write-Host "Next owner-gated slice: v014-p2-s1 - Run smoke check"
Write-Host "Mode: active-slice validation only; full cumulative audit is not run by this command"

$issues = 0

function Pass($msg) { Write-Host "PASS: $msg" }
function Fail($msg) { Write-Host "FAIL: $msg"; $script:issues += 1 }

function CheckPath($rel) {
  $path = Join-Path $RepoRoot $rel
  if (Test-Path $path) { Pass "$rel exists" } else { Fail "$rel missing" }
}

function CheckNotPath($rel) {
  $path = Join-Path $RepoRoot $rel
  if (Test-Path $path) { Fail "$rel should not exist" } else { Pass "$rel absent as expected" }
}

function CheckText($rel, $needle) {
  $path = Join-Path $RepoRoot $rel
  if (-not (Test-Path $path)) { Fail "$rel missing"; return }
  $text = Get-Content $path -Raw
  if ($text.Contains($needle)) { Pass "$rel contains [$needle]" } else { Fail "missing text [$needle] in $rel" }
}

function CheckNoText($rel, $needle) {
  $path = Join-Path $RepoRoot $rel
  if (-not (Test-Path $path)) { Fail "$rel missing"; return }
  $text = Get-Content $path -Raw
  if ($text.Contains($needle)) { Fail "$rel contains stale text [$needle]" } else { Pass "$rel does not contain stale text [$needle]" }
}

function CheckJsonValid($rel) {
  $path = Join-Path $RepoRoot $rel
  if (-not (Test-Path $path)) { Fail "$rel missing"; return }
  try { $null = (Get-Content $path -Raw) | ConvertFrom-Json; Pass "$rel valid JSON" } catch { Fail "$rel is not valid JSON" }
}

function CheckJsonText($rel, $needle) {
  $path = Join-Path $RepoRoot $rel
  if (-not (Test-Path $path)) { Fail "$rel missing"; return }
  try {
    $raw = Get-Content $path -Raw
    $null = $raw | ConvertFrom-Json
    if ($raw.Contains($needle)) { Pass "$rel valid JSON and contains [$needle]" } else { Fail "missing JSON text [$needle] in $rel" }
  } catch { Fail "$rel is not valid JSON" }
}

Write-Host ""
Write-Host "Active-slice metadata"
CheckJsonValid "full-roadmap.json"
CheckJsonText "full-roadmap.json" '"current_linear_development_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"current_status": "v014-p1-s9 ready for Thor review"'
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p1_s8_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v014_p1_s9_owner_checker_review_gate_added": true'
CheckJsonText "full-roadmap.json" '"normal_slice_check_remains_short_v014_p1_s9": true'
CheckJsonText "full-roadmap.json" '"full_cumulative_smoke_not_default_per_slice_v014_p1_s9": true'
CheckJsonText "full-roadmap.json" '"phase2_started_automatically_v014_p1_s9": false'

Write-Host ""
Write-Host "Current-slice artifacts"
CheckPath "docs\ui\v014-p1-s9-master-home-owner-checker-review-gate.md"
CheckPath "docs\evidence\v014-p1-s9-owner-checker-review-gate-ledger.md"
CheckPath "docs\reviews\v014-p1-s9-owner-checker-review-gate.md"
CheckPath "docs\smoke\v014-p1-s9-owner-checker-review-gate-check.md"
CheckPath "docs\progress\v014-p1-s9-evidence.md"
CheckPath "docs\acceptance-tests\v014-p1-s9.md"
CheckPath "docs\dev-prompts\v014-p1-s9.md"
CheckPath "docs\patches\v014-p1-s9-patch-readme.md"
CheckPath "docs\ui\v014-p1-s9-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json\v014-p1-s9-manifest.json"
CheckPath "CLEANUP\PATCH-INSTRUCTIONS-v014-p1-s9.md"
CheckPath "CLEANUP\PATCH-README-v014-p1-s9.md"
CheckPath "CLEANUP\changed-files-v014-p1-s9.json"
CheckNotPath "v014-p1-s9-manifest.json"
CheckJsonValid "Manifest json\v014-p1-s9-manifest.json"
CheckJsonValid "CLEANUP\changed-files-v014-p1-s9.json"

Write-Host ""
Write-Host "Short-check path"
CheckPath "scripts\master_system_active_slice_check.ps1"
CheckPath "scripts\master_system_quick_check.cmd"
CheckPath "scripts\master_system_quick_check.ps1"
CheckPath "scripts\master_system_v014_p1_s9_check.cmd"
CheckPath "scripts\master_system_v014_p1_s9_check.ps1"
CheckText "scripts\master_system_v014_p1_s9_check.ps1" "active-slice validation"
CheckText "scripts\master_system_quick_check.ps1" "master_system_active_slice_check.ps1"
CheckText "docs\smoke\v014-p1-s9-owner-checker-review-gate-check.md" "This command uses the fast active-slice validation path."
CheckText "docs\patches\v014-p1-s9-patch-readme.md" "The normal slice command is intentionally short."
CheckText "docs\progress\v014-p1-s9-evidence.md" "Full cumulative audit command: .\scripts\master_system_smoke_check.cmd"

Write-Host ""
Write-Host "Visible current state"
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "README.md" "Next planned slice: v014-p2-s1 - Run smoke check"
CheckText "README.md" "Full cumulative audit command: .\scripts\master_system_smoke_check.cmd"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "Next owner-gated slice: v014-p2-s1 - Run smoke check"
CheckText "apps\master-system\web\routes\master\index.html" "v014 Phase 1 owner checker review gate"
CheckText "apps\master-system\web\routes\master\index.html" "The normal checker remains active-slice validation, not the full cumulative audit."
CheckText "apps\master-system\web\routes\master\index.html" "v014-p2-s1 stays locked until Thor explicitly approves this gate."

Write-Host ""
Write-Host "Stale checker expectation guard"
CheckText "scripts\master_system_smoke_check.ps1" "Active slice: v014-p1-s9"
CheckText "scripts\master_system_smoke_check.ps1" "Last approved slice: v014-p1-s8"
CheckText "scripts\master_system_smoke_check.ps1" "Next owner-gated slice: v014-p2-s1 - Run smoke check"
CheckText "scripts\master_system_v01_check.ps1" "Active slice: v014-p1-s9"
CheckText "scripts\master_system_v01_check.ps1" "Last approved slice: v014-p1-s8"
CheckText "scripts\master_system_v01_check.ps1" "Next owner-gated slice: v014-p2-s1 - Run smoke check"
CheckNoText "scripts\master_system_smoke_check.ps1" '"current_slice": "v014-p1-s8"'
CheckNoText "scripts\master_system_smoke_check.ps1" '"last_approved_slice": "v014-p1-s7"'
CheckNoText "scripts\master_system_smoke_check.ps1" '"next_slice": "v014-p1-s9 - Owner checker review gate"'
CheckNoText "scripts\master_system_v01_check.ps1" '"current_slice": "v014-p1-s8"'
CheckNoText "scripts\master_system_v01_check.ps1" '"last_approved_slice": "v014-p1-s7"'
CheckNoText "scripts\master_system_v01_check.ps1" '"next_slice": "v014-p1-s9 - Owner checker review gate"'

Write-Host ""
Write-Host "Safety boundary"
CheckJsonText "full-roadmap.json" '"live_checker_runner_built_v014_p1_s9": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_checker_built_v014_p1_s9": false'
CheckJsonText "full-roadmap.json" '"checker_log_parser_built_v014_p1_s9": false'
CheckJsonText "full-roadmap.json" '"runtime_route_server_api_built_v014_p1_s9": false'
CheckJsonText "full-roadmap.json" '"api_route_added_v014_p1_s9": false'
CheckJsonText "full-roadmap.json" '"command_runner_added_v014_p1_s9": false'
CheckJsonText "full-roadmap.json" '"automation_enabled_v014_p1_s9": false'
CheckJsonText "full-roadmap.json" '"release_published_v014_p1_s9": false'
CheckJsonText "full-roadmap.json" '"deployment_performed_v014_p1_s9": false'
CheckJsonText "full-roadmap.json" '"github_push_performed_v014_p1_s9": false'
CheckJsonText "full-roadmap.json" '"git_tag_created_v014_p1_s9": false'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
}

Write-Host ""
Write-Host "RESULT: FAIL ($issues issue(s))"
exit 1
