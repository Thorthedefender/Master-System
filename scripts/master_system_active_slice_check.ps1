$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$issues = 0

function Fail([string]$message) {
  Write-Host "FAIL $message"
  $script:issues += 1
}
function CheckPath([string]$rel) {
  $p = Join-Path $RepoRoot $rel
  if (Test-Path $p) { Write-Host "OK path $rel" } else { Fail "missing path $rel" }
}
function CheckNoPath([string]$rel) {
  $p = Join-Path $RepoRoot $rel
  if (Test-Path $p) { Fail "unexpected path $rel" } else { Write-Host "OK absent $rel" }
}
function CheckText([string]$rel, [string]$needle) {
  $p = Join-Path $RepoRoot $rel
  if (-not (Test-Path $p)) { Fail "missing file $rel"; return }
  $text = Get-Content -Raw $p
  if ($text.Contains($needle)) { Write-Host "OK text $rel :: $needle" } else { Fail "missing text in $rel :: $needle" }
}
function CheckNoText([string]$rel, [string]$needle) {
  $p = Join-Path $RepoRoot $rel
  if (-not (Test-Path $p)) { Fail "missing file $rel"; return }
  $text = Get-Content -Raw $p
  if ($text.Contains($needle)) { Fail "stale text in $rel :: $needle" } else { Write-Host "OK no stale text $rel :: $needle" }
}
function CheckJsonText([string]$rel, [string]$needle) {
  $p = Join-Path $RepoRoot $rel
  if (-not (Test-Path $p)) { Fail "missing JSON file $rel"; return }
  $raw = Get-Content -Raw $p
  try { $null = $raw | ConvertFrom-Json } catch { Fail "invalid JSON $rel :: $($_.Exception.Message)"; return }
  if ($raw.Contains($needle)) { Write-Host "OK json $rel :: $needle" } else { Fail "missing JSON text in $rel :: $needle" }
}

Write-Host "Master System active-slice validation"
Write-Host "Active slice: v015-p3-s8"
Write-Host "Last approved slice: v015-p3-s7"
Write-Host "Next owner-gated slice: none - v015 lock review final; next version requires explicit Thor request"

Write-Host ""
Write-Host "Required files"
$required = @(
  'README.md',
  'full-roadmap.md',
  'full-roadmap.json',
  'apps/master-system/web/routes/master/index.html',
  'docs/checks/v015-p3-s8-phase-version-lock-check.md',
  'docs/evidence/v015-p3-s8-phase-version-lock-ledger.md',
  'docs/evidence/v015-p3-s8-phase-version-lock.json',
  'docs/maps/v015-p3-s8-phase-version-lock-map.md',
  'docs/ui/v015-p3-s8-master-home-phase-version-lock.md',
  'docs/ui/v015-p3-s8-master-home-previous-index-snapshot.html.txt',
  'docs/governance/v015-p3-s8-phase-version-lock.md',
  'docs/reviews/v015-p3-s8-phase-version-lock.md',
  'docs/smoke/v015-p3-s8-phase-version-lock-smoke.md',
  'docs/progress/v015-p3-s8-evidence.md',
  'docs/acceptance-tests/v015-p3-s8.md',
  'docs/dev-prompts/v015-p3-s8.md',
  'docs/patches/v015-p3-s8-patch-readme.md',
  'docs/releases/v0.1.0-notes.md',
  'Manifest json/v015-p3-s8-manifest.json',
  'CLEANUP/changed-files-v015-p3-s8.json',
  'CLEANUP/PATCH-INSTRUCTIONS-v015-p3-s8.md',
  'CLEANUP/PATCH-README-v015-p3-s8.md',
  'scripts/master_system_active_slice_check.ps1',
  'scripts/master_system_v015_p3_s8_check.ps1',
  'scripts/master_system_v015_p3_s8_check.cmd'
)
foreach ($rel in $required) { CheckPath $rel }
CheckNoPath 'v015-p3-s8-manifest.json'

Write-Host ""
Write-Host "Roadmap JSON state"
CheckJsonText 'full-roadmap.json' '"current_linear_development_slice": "v015-p3-s8"'
CheckJsonText 'full-roadmap.json' '"current_status": "v015-p3-s8 ready for Thor review"'
CheckJsonText 'full-roadmap.json' '"current_phase": "v015-p3"'
CheckJsonText 'full-roadmap.json' '"current_slice": "v015-p3-s8"'
CheckJsonText 'full-roadmap.json' '"last_approved_slice": "v015-p3-s7"'
CheckJsonText 'full-roadmap.json' '"next_slice": "none - v015 lock review final; next version requires explicit Thor request"'
CheckJsonText 'full-roadmap.json' '"v015_p3_s7_owner_approved": true'
CheckJsonText 'full-roadmap.json' '"v015_p3_s8_phase_version_lock_record_added": true'
CheckJsonText 'full-roadmap.json' '"v015_p3_s8_root_level_manifest_created": false'
CheckJsonText 'full-roadmap.json' '"v015_p3_s8_lock_item_count": 12'
CheckJsonText 'full-roadmap.json' '"v015_p3_s8_verification_rule_count": 12'
CheckJsonText 'full-roadmap.json' '"v015_p3_s8_evidence_target_count": 25'
CheckJsonText 'full-roadmap.json' '"phase_version_locked_for_owner_review_v015_p3_s8": true'
CheckJsonText 'full-roadmap.json' '"phase_version_locked_v015_p3_s8": true'
CheckJsonText 'full-roadmap.json' '"release_published_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"deployment_performed_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"github_push_performed_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"git_tag_created_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"v015_p3_s8_next_version_started_automatically": false'
CheckJsonText 'full-roadmap.json' '"v015_p3_s8_next_phase_started_automatically": false'
CheckJsonText 'full-roadmap.json' '"owner_gate_bypass_enabled_v015_p3_s8": false'

Write-Host ""
Write-Host "Readable docs and static UI"
CheckText 'README.md' 'Current slice: v015-p3-s8'
CheckText 'README.md' 'Next planned slice: none - v015 lock review final; next version requires explicit Thor request'
CheckText 'README.md' 'Phase/version lock record: docs/governance/v015-p3-s8-phase-version-lock.md'
CheckText 'full-roadmap.md' 'Current slice: v015-p3-s8'
CheckText 'full-roadmap.md' 'Title: Lock phase/version'
CheckText 'full-roadmap.md' 'No next phase or next version begins automatically'
CheckText 'apps/master-system/web/routes/master/index.html' 'data-slice="v015-p3-s8"'
CheckText 'apps/master-system/web/routes/master/index.html' 'APPROVED: v015-p3-s7 recorded'
CheckText 'apps/master-system/web/routes/master/index.html' 'Phase/version lock record added:'
CheckText 'apps/master-system/web/routes/master/index.html' 'Next version started automatically:'
CheckText 'apps/master-system/web/routes/master/index.html' 'Owner-gate bypass enabled:'
CheckText 'docs/governance/v015-p3-s8-phase-version-lock.md' 'Passing checks alone does not approve this slice.'
CheckText 'docs/evidence/v015-p3-s8-phase-version-lock-ledger.md' '## Not started / not built'

Write-Host ""
Write-Host "Checker continuity"
CheckPath 'scripts/master_system_quick_check.cmd'
CheckPath 'scripts/master_system_quick_check.ps1'
CheckPath 'scripts/master_system_smoke_check.cmd'
CheckPath 'scripts/master_system_smoke_check.ps1'
CheckPath 'scripts/master_system_v01_check.cmd'
CheckPath 'scripts/master_system_v01_check.ps1'
CheckText 'scripts/master_system_v015_p3_s8_check.ps1' 'active-slice validation'
CheckText 'scripts/master_system_quick_check.ps1' 'master_system_active_slice_check.ps1'
CheckText 'docs/checks/v015-p3-s8-phase-version-lock-check.md' 'Full cumulative smoke is not the default per-slice gate.'

Write-Host ""
Write-Host "Stale current-state guard"
CheckNoText 'scripts/master_system_v015_p3_s8_check.ps1' 'Active slice: v015-p3-s7'
CheckNoText 'scripts/master_system_v015_p3_s8_check.ps1' 'Last approved slice: v015-p3-s6'
CheckNoText 'scripts/master_system_v015_p3_s8_check.ps1' 'Next owner-gated slice: v015-p3-s8 - Lock phase/version'

Write-Host ""
Write-Host "Safety boundary"
CheckJsonText 'full-roadmap.json' '"release_package_built_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"release_artifact_uploaded_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"production_release_created_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"runtime_route_server_api_built_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"api_route_added_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"command_runner_added_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"automation_enabled_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"live_checker_runner_built_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"ui_triggered_checker_built_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"live_data_connected_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"database_added_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"credentials_requested_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"rollback_script_executed_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"automatic_rollback_built_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"rescue_runner_built_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"live_rescue_runner_built_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"automatic_recovery_enabled_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"ui_file_overwrite_built_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"state_restore_runner_built_v015_p3_s8": false'
CheckJsonText 'full-roadmap.json' '"snapshot_restore_runner_built_v015_p3_s8": false'

Write-Host ""
if ($issues -eq 0) {
  Write-Host "RESULT: PASS"
  exit 0
}
Write-Host "RESULT: FAIL ($issues issue(s))"
exit 1
