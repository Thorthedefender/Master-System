$ErrorActionPreference = "Stop"

Write-Host "Master System active slice check"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Write-Host "Repo root: repository root resolved from scripts directory"
Write-Host "Active slice: v015-p1-s12"
Write-Host "Last approved slice: v015-p1-s11"
Write-Host "Next owner-gated slice: v015-p2-s1 - List required checks"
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
CheckJsonText "full-roadmap.json" '"current_linear_development_slice": "v015-p1-s12"'
CheckJsonText "full-roadmap.json" '"current_status": "v015-p1-s12 ready for Thor review"'
CheckJsonText "full-roadmap.json" '"current_phase": "v015-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v015-p1-s12"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v015-p1-s11"'
CheckJsonText "full-roadmap.json" '"next_slice": "v015-p2-s1 - List required checks"'
CheckJsonText "full-roadmap.json" '"v015_p1_s11_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v015_p1_complete_through": "v015-p1-s11"'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_owner_approval_gate_added": true'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_phase_owner_approval_pending": true'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_phase_owner_approved": false'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_phase2_start_locked": true'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_gate_check_count": 12'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_approval_rule_count": 10'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_lock_item_count": 12'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_not_started_category_count": 20'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_evidence_target_count": 23'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_result_target": "RESULT: PASS"'
CheckJsonText "full-roadmap.json" '"normal_slice_check_remains_short_v015_p1_s12": true'
CheckJsonText "full-roadmap.json" '"full_cumulative_smoke_not_default_per_slice_v015_p1_s12": true'
CheckJsonText "full-roadmap.json" '"v015_p2_s1_started_automatically_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_manifest_path": "Manifest json/v015-p1-s12-manifest.json"'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_changed_files_path": "CLEANUP/changed-files-v015-p1-s12.json"'

Write-Host ""
Write-Host "Current-slice artifacts"
CheckPath "docs/checks/v015-p1-s12-owner-approval-gate.md"
CheckPath "docs/evidence/v015-p1-s12-owner-approval-gate-ledger.md"
CheckPath "docs/evidence/v015-p1-s12-owner-approval-gate.json"
CheckPath "docs/maps/v015-p1-s12-owner-approval-gate-map.md"
CheckPath "docs/ui/v015-p1-s12-master-home-owner-approval-gate.md"
CheckPath "docs/reviews/v015-p1-s12-owner-approval-gate-review.md"
CheckPath "docs/smoke/v015-p1-s12-owner-approval-gate-smoke.md"
CheckPath "docs/progress/v015-p1-s12-evidence.md"
CheckPath "docs/acceptance-tests/v015-p1-s12.md"
CheckPath "docs/dev-prompts/v015-p1-s12.md"
CheckPath "docs/patches/v015-p1-s12-patch-readme.md"
CheckPath "docs/releases/v015-p1-s12-owner-approval-gate-note.md"
CheckPath "docs/ui/v015-p1-s12-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v015-p1-s12-manifest.json"
CheckPath "CLEANUP/PATCH-INSTRUCTIONS-v015-p1-s12.md"
CheckPath "CLEANUP/PATCH-README-v015-p1-s12.md"
CheckPath "CLEANUP/changed-files-v015-p1-s12.json"
CheckNotPath "v015-p1-s12-manifest.json"
CheckJsonValid "Manifest json/v015-p1-s12-manifest.json"
CheckJsonValid "CLEANUP/changed-files-v015-p1-s12.json"
CheckJsonValid "docs/evidence/v015-p1-s12-owner-approval-gate.json"

Write-Host ""
Write-Host "Owner approval gate evidence"
CheckText "docs/checks/v015-p1-s12-owner-approval-gate.md" "Owner Approval Gate"
CheckText "docs/checks/v015-p1-s12-owner-approval-gate.md" "Gate checks: 12"
CheckText "docs/checks/v015-p1-s12-owner-approval-gate.md" "Approval rules: 10"
CheckText "docs/checks/v015-p1-s12-owner-approval-gate.md" "Lock items: 12"
CheckText "docs/checks/v015-p1-s12-owner-approval-gate.md" "Normal p1-s12 check uses the fast active-slice checker."
CheckText "docs/checks/v015-p1-s12-owner-approval-gate.md" "Full cumulative audit is not the default per-slice gate."
CheckText "docs/evidence/v015-p1-s12-owner-approval-gate-ledger.md" "APPROVED: v015-p1-s11 is recorded."
CheckText "docs/evidence/v015-p1-s12-owner-approval-gate-ledger.md" "Owner approval gate added: true"
CheckText "docs/evidence/v015-p1-s12-owner-approval-gate-ledger.md" "Phase owner approved: false"
CheckText "docs/evidence/v015-p1-s12-owner-approval-gate-ledger.md" "Phase 2 start locked: true"
CheckText "docs/maps/v015-p1-s12-owner-approval-gate-map.md" "This map records where the v015 Phase 1 owner approval gate is visible and documented."
CheckText "docs/ui/v015-p1-s12-master-home-owner-approval-gate.md" "v015 Phase 1 owner approval gate"
CheckText "docs/ui/v015-p1-s12-master-home-owner-approval-gate.md" "Phase 2 started automatically: false"
CheckText "docs/ui/v015-p1-s12-master-home-owner-approval-gate.md" "v015-p2-s1 - List required checks remains locked until owner approval."
CheckText "docs/smoke/v015-p1-s12-owner-approval-gate-smoke.md" "RESULT: PASS"
CheckText "docs/progress/v015-p1-s12-evidence.md" "Phase owner approved: false."
CheckText "docs/progress/v015-p1-s12-evidence.md" "Phase 2 started automatically: false."
CheckText "docs/acceptance-tests/v015-p1-s12.md" "Phase owner approved remains false."
CheckText "docs/acceptance-tests/v015-p1-s12.md" "Phase 2 start locked is true."
CheckText "docs/patches/v015-p1-s12-patch-readme.md" "The normal check remains short."

Write-Host ""
Write-Host "Visible current state"
CheckText "README.md" "Current phase: v015-p1 - Build/update increment"
CheckText "README.md" "Current slice: v015-p1-s12"
CheckText "README.md" "Next planned slice: v015-p2-s1 - List required checks"
CheckText "README.md" "## v015-p1-s12 Current State"
CheckText "full-roadmap.md" "Current slice: v015-p1-s12"
CheckText "full-roadmap.md" "Next owner-gated slice: v015-p2-s1 - List required checks"
CheckText "apps/master-system/web/routes/master/index.html" "v015 Phase 1 owner approval gate"
CheckText "apps/master-system/web/routes/master/index.html" "Gate checks:"
CheckText "apps/master-system/web/routes/master/index.html" "Approval rules:"
CheckText "apps/master-system/web/routes/master/index.html" "Phase owner approval pending:"
CheckText "apps/master-system/web/routes/master/index.html" "Phase owner approved:"
CheckText "apps/master-system/web/routes/master/index.html" "Phase 2 started automatically:"
CheckText "apps/master-system/web/routes/master/index.html" "v015-p2-s1 - List required checks remains locked until owner approval."

Write-Host ""
Write-Host "Short-check continuity"
CheckPath "scripts/master_system_active_slice_check.ps1"
CheckPath "scripts/master_system_quick_check.cmd"
CheckPath "scripts/master_system_quick_check.ps1"
CheckPath "scripts/master_system_v015_p1_s12_check.cmd"
CheckPath "scripts/master_system_v015_p1_s12_check.ps1"
CheckText "scripts/master_system_v015_p1_s12_check.ps1" "active-slice validation"
CheckText "scripts/master_system_quick_check.ps1" "master_system_active_slice_check.ps1"
CheckText "docs/checks/v015-p1-s12-owner-approval-gate.md" "Normal p1-s12 check uses the fast active-slice checker."

Write-Host ""
Write-Host "Stale current-state guard"
CheckNoText "scripts/master_system_v015_p1_s12_check.ps1" "Active slice: v015-p1-s11"
CheckNoText "scripts/master_system_v015_p1_s12_check.ps1" "Last approved slice: v015-p1-s10"
CheckNoText "scripts/master_system_v015_p1_s12_check.ps1" "Next owner-gated slice: v015-p1-s12 - Owner approval gate"

Write-Host ""
Write-Host "Safety boundary false flags"
CheckJsonText "full-roadmap.json" '"release_published_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"deployment_performed_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"github_push_performed_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"git_tag_created_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"runtime_route_server_api_built_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"api_route_added_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"command_runner_added_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"shell_runner_added_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"automation_enabled_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"live_data_connected_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"database_added_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"credentials_requested_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"secrets_stored_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_checker_built_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"automatic_approval_enabled_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"owner_gate_bypass_enabled_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"future_slice_auto_start_enabled_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"phase2_started_automatically_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"v015_p2_s1_started_automatically_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"evidence_deleted_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"roadmap_history_removed_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"manifest_history_removed_v015_p1_s12": false'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_passing_checks_approve_next_phase": false'
CheckJsonText "full-roadmap.json" '"v015_p1_s12_passing_checks_approve_owner_gate": false'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
}
Write-Host ""
Write-Host "RESULT: FAIL ($issues issue(s))"
exit 1
