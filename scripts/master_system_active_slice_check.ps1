$ErrorActionPreference = "Stop"

Write-Host "Master System active slice check"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Write-Host "Repo root: repository root resolved from scripts directory"
Write-Host "Active slice: v014-p3-s7"
Write-Host "Last approved slice: v014-p3-s6"
Write-Host "Next owner-gated slice: v015-p0-s1 - Confirm finish static foundation, evidence, smoke checks, rollback notes, and v0.1 lock"
Write-Host "Mode: active-slice validation only; full cumulative audit is not run by this command"

$issues = 0

function Pass($msg) { Write-Host "PASS: $msg" }
function Fail($msg) { Write-Host "FAIL: $msg"; $script:issues += 1 }
function CheckPath($rel) { $path = Join-Path $RepoRoot $rel; if (Test-Path $path) { Pass "$rel exists" } else { Fail "$rel missing" } }
function CheckNotPath($rel) { $path = Join-Path $RepoRoot $rel; if (Test-Path $path) { Fail "$rel should not exist" } else { Pass "$rel absent as expected" } }
function CheckText($rel, $needle) { $path = Join-Path $RepoRoot $rel; if (-not (Test-Path $path)) { Fail "$rel missing"; return }; $text = Get-Content $path -Raw; if ($text.Contains($needle)) { Pass "$rel contains [$needle]" } else { Fail "missing text [$needle] in $rel" } }
function CheckNoText($rel, $needle) { $path = Join-Path $RepoRoot $rel; if (-not (Test-Path $path)) { Fail "$rel missing"; return }; $text = Get-Content $path -Raw; if ($text.Contains($needle)) { Fail "$rel contains stale text [$needle]" } else { Pass "$rel does not contain stale text [$needle]" } }
function CheckJsonValid($rel) { $path = Join-Path $RepoRoot $rel; if (-not (Test-Path $path)) { Fail "$rel missing"; return }; try { $null = (Get-Content $path -Raw) | ConvertFrom-Json; Pass "$rel valid JSON" } catch { Fail "$rel is not valid JSON" } }
function CheckJsonText($rel, $needle) { $path = Join-Path $RepoRoot $rel; if (-not (Test-Path $path)) { Fail "$rel missing"; return }; try { $raw = Get-Content $path -Raw; $null = $raw | ConvertFrom-Json; if ($raw.Contains($needle)) { Pass "$rel valid JSON and contains [$needle]" } else { Fail "missing JSON text [$needle] in $rel" } } catch { Fail "$rel is not valid JSON" } }

Write-Host ""
Write-Host "Active-slice metadata"
CheckJsonValid "full-roadmap.json"
CheckJsonText "full-roadmap.json" '"current_linear_development_slice": "v014-p3-s7"'
CheckJsonText "full-roadmap.json" '"current_status": "v014-p3-s7 ready for Thor review"'
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p3"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p3-s7"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p3-s6"'
CheckJsonText "full-roadmap.json" '"next_slice": "v015-p0-s1 - Confirm finish static foundation, evidence, smoke checks, rollback notes, and v0.1 lock"'
CheckJsonText "full-roadmap.json" '"v014_p3_s6_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v014_p3_complete_through": "v014-p3-s6"'
CheckJsonText "full-roadmap.json" '"v014_p3_s7_phase_approval_lock_recorded": true'
CheckJsonText "full-roadmap.json" '"v014_p3_s7_manifest_path": "Manifest json/v014-p3-s7-manifest.json"'
CheckJsonText "full-roadmap.json" '"v014_p3_s7_changed_files_path": "CLEANUP/changed-files-v014-p3-s7.json"'
CheckJsonText "full-roadmap.json" '"normal_slice_check_remains_short_v014_p3_s7": true'
CheckJsonText "full-roadmap.json" '"full_cumulative_smoke_not_default_per_slice_v014_p3_s7": true'
CheckJsonText "full-roadmap.json" '"phase_approval_lock_result_target_v014_p3_s7": "RESULT: PASS"'
CheckJsonText "full-roadmap.json" '"phase_approval_lock_issue_count_v014_p3_s7": 0'
CheckJsonText "full-roadmap.json" '"phase_approval_lock_item_count_v014_p3_s7": 12'
CheckJsonText "full-roadmap.json" '"passing_checks_approve_phase_lock_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"passing_checks_approve_next_version_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"v015_p0_s1_prepared_as_next_locked_candidate_v014_p3_s7": true'
CheckJsonText "full-roadmap.json" '"v015_p0_s1_started_automatically_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"next_version_started_v014_p3_s7": false'

Write-Host ""
Write-Host "Current-slice artifacts"
CheckPath "docs/governance/v014-p3-s7-phase-approval-lock.md"
CheckPath "docs/ui/v014-p3-s7-master-home-phase-approval-lock.md"
CheckPath "docs/evidence/v014-p3-s7-phase-approval-lock-ledger.md"
CheckPath "docs/reviews/v014-p3-s7-phase-approval-lock-review.md"
CheckPath "docs/smoke/v014-p3-s7-phase-approval-lock-smoke.md"
CheckPath "docs/progress/v014-p3-s7-evidence.md"
CheckPath "docs/acceptance-tests/v014-p3-s7.md"
CheckPath "docs/dev-prompts/v014-p3-s7.md"
CheckPath "docs/patches/v014-p3-s7-patch-readme.md"
CheckPath "docs/ui/v014-p3-s7-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v014-p3-s7-manifest.json"
CheckPath "CLEANUP/PATCH-INSTRUCTIONS-v014-p3-s7.md"
CheckPath "CLEANUP/PATCH-README-v014-p3-s7.md"
CheckPath "CLEANUP/changed-files-v014-p3-s7.json"
CheckNotPath "v014-p3-s7-manifest.json"
CheckJsonValid "Manifest json/v014-p3-s7-manifest.json"
CheckJsonValid "CLEANUP/changed-files-v014-p3-s7.json"

Write-Host ""
Write-Host "Phase approval lock evidence"
CheckText "docs/governance/v014-p3-s7-phase-approval-lock.md" "Phase Approval Lock"
CheckText "docs/governance/v014-p3-s7-phase-approval-lock.md" "v015 does not begin automatically."
CheckText "docs/governance/v014-p3-s7-phase-approval-lock.md" "Passing checks alone does not approve v014-p3-s7."
CheckText "docs/evidence/v014-p3-s7-phase-approval-lock-ledger.md" "Phase approval lock item count: 12"
CheckText "docs/evidence/v014-p3-s7-phase-approval-lock-ledger.md" "Expected normal result: RESULT: PASS"
CheckText "docs/evidence/v014-p3-s7-phase-approval-lock-ledger.md" "v015 started automatically: false"
CheckText "docs/evidence/v014-p3-s7-phase-approval-lock-ledger.md" "Passing checks approve next version: false"
CheckText "docs/smoke/v014-p3-s7-phase-approval-lock-smoke.md" "RESULT: PASS"
CheckText "docs/progress/v014-p3-s7-evidence.md" "v015-p0-s1 - Confirm finish static foundation, evidence, smoke checks, rollback notes, and v0.1 lock remains locked until owner approval."
CheckText "docs/acceptance-tests/v014-p3-s7.md" "v015 does not begin automatically."
CheckText "docs/patches/v014-p3-s7-patch-readme.md" "phase approval lock"

Write-Host ""
Write-Host "Visible current state"
CheckText "README.md" "Current phase: v014-p3 - Stability and phase lock"
CheckText "README.md" "Current slice: v014-p3-s7"
CheckText "README.md" "Next planned slice: v015-p0-s1 - Confirm finish static foundation, evidence, smoke checks, rollback notes, and v0.1 lock"
CheckText "README.md" "## v014-p3-s7 Current State"
CheckText "full-roadmap.md" "Current slice: v014-p3-s7"
CheckText "full-roadmap.md" "Next owner-gated slice: v015-p0-s1 - Confirm finish static foundation, evidence, smoke checks, rollback notes, and v0.1 lock"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 3 phase approval lock"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 3 complete through: v014-p3-s6"
CheckText "apps/master-system/web/routes/master/index.html" "v015 does not begin automatically."
CheckText "apps/master-system/web/routes/master/index.html" "APPROVED: v014-p3-s7 is required before v015 work may start."

Write-Host ""
Write-Host "Short-check continuity"
CheckPath "scripts/master_system_active_slice_check.ps1"
CheckPath "scripts/master_system_quick_check.cmd"
CheckPath "scripts/master_system_quick_check.ps1"
CheckPath "scripts/master_system_v014_p3_s7_check.cmd"
CheckPath "scripts/master_system_v014_p3_s7_check.ps1"
CheckText "scripts/master_system_v014_p3_s7_check.ps1" "active-slice validation"
CheckText "scripts/master_system_quick_check.ps1" "master_system_active_slice_check.ps1"
CheckText "docs/governance/v014-p3-s7-phase-approval-lock.md" "Normal p3-s7 check uses the fast active-slice checker."
CheckText "docs/governance/v014-p3-s7-phase-approval-lock.md" "Full cumulative audit is retained for intentional deep review only."

Write-Host ""
Write-Host "Stale current-state guard"
CheckNoText "scripts/master_system_v014_p3_s7_check.ps1" "Active slice: v014-p3-s6"
CheckNoText "scripts/master_system_v014_p3_s7_check.ps1" "Last approved slice: v014-p3-s5"
CheckNoText "scripts/master_system_v014_p3_s7_check.ps1" "Next owner-gated slice: v014-p3-s7 - Phase approval lock"

Write-Host ""
Write-Host "Safety boundary"
CheckJsonText "full-roadmap.json" '"release_published_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"deployment_performed_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"github_push_performed_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"git_tag_created_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"v015_p0_s1_started_automatically_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"next_version_started_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_checker_built_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"full_cumulative_audit_default_gate_built_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"runtime_route_server_api_built_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"api_route_added_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"command_runner_added_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"automation_enabled_v014_p3_s7": false'
CheckJsonText "full-roadmap.json" '"live_data_connected_v014_p3_s7": false'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
}

Write-Host ""
Write-Host "RESULT: FAIL ($issues issue(s))"
exit 1
