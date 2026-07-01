$ErrorActionPreference = "Stop"

Write-Host "Master System active slice check"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Write-Host "Repo root: repository root resolved from scripts directory"
Write-Host "Active slice: v015-p1-s6"
Write-Host "Last approved slice: v015-p1-s5"
Write-Host "Next owner-gated slice: v015-p1-s7 - Add fallback/error copy"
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
CheckJsonText "full-roadmap.json" '"current_linear_development_slice": "v015-p1-s6"'
CheckJsonText "full-roadmap.json" '"current_status": "v015-p1-s6 ready for Thor review"'
CheckJsonText "full-roadmap.json" '"current_phase": "v015-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v015-p1-s6"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v015-p1-s5"'
CheckJsonText "full-roadmap.json" '"next_slice": "v015-p1-s7 - Add fallback/error copy"'
CheckJsonText "full-roadmap.json" '"v015_p1_s5_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v015_p1_complete_through": "v015-p1-s5"'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_owner_requested": true'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_visible_readable_evidence_added": true'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_phase1_scaffold_visibility_confirmed": true'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_visible_evidence_item_count": 12'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_readability_rule_count": 8'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_evidence_target_count": 20'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_not_started_category_count": 14'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_scaffold_status": "inert-planned-only"'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_activation_status": "not-started"'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_runtime_behavior_changed": false'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_data_connection_status": "not-started"'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_fallback_error_copy_deferred_to": "v015-p1-s7"'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_owner_gate_required_before_next_slice": true'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_result_target": "RESULT: PASS"'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_issue_count": 0'
CheckJsonText "full-roadmap.json" '"normal_slice_check_remains_short_v015_p1_s6": true'
CheckJsonText "full-roadmap.json" '"full_cumulative_smoke_not_default_per_slice_v015_p1_s6": true'
CheckJsonText "full-roadmap.json" '"v015_p1_s7_started_automatically_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_manifest_path": "Manifest json/v015-p1-s6-manifest.json"'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_changed_files_path": "CLEANUP/changed-files-v015-p1-s6.json"'

Write-Host ""
Write-Host "Current-slice artifacts"
CheckPath "docs/evidence/v015-p1-s6-visible-readable-evidence.md"
CheckPath "docs/evidence/v015-p1-s6-visible-readable-ledger.md"
CheckPath "docs/evidence/v015-p1-s6-visible-readable-evidence.json"
CheckPath "docs/maps/v015-p1-s6-visible-readable-map.md"
CheckPath "docs/ui/v015-p1-s6-master-home-visible-readable-evidence.md"
CheckPath "docs/reviews/v015-p1-s6-visible-readable-review.md"
CheckPath "docs/smoke/v015-p1-s6-visible-readable-smoke.md"
CheckPath "docs/progress/v015-p1-s6-evidence.md"
CheckPath "docs/acceptance-tests/v015-p1-s6.md"
CheckPath "docs/dev-prompts/v015-p1-s6.md"
CheckPath "docs/patches/v015-p1-s6-patch-readme.md"
CheckPath "docs/releases/v015-p1-s6-visible-readable-note.md"
CheckPath "docs/ui/v015-p1-s6-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v015-p1-s6-manifest.json"
CheckPath "CLEANUP/PATCH-INSTRUCTIONS-v015-p1-s6.md"
CheckPath "CLEANUP/PATCH-README-v015-p1-s6.md"
CheckPath "CLEANUP/changed-files-v015-p1-s6.json"
CheckNotPath "v015-p1-s6-manifest.json"
CheckJsonValid "Manifest json/v015-p1-s6-manifest.json"
CheckJsonValid "CLEANUP/changed-files-v015-p1-s6.json"
CheckJsonValid "docs/evidence/v015-p1-s6-visible-readable-evidence.json"

Write-Host ""
Write-Host "Visible/readable evidence"
CheckText "docs/evidence/v015-p1-s6-visible-readable-evidence.md" "Visible/Readable Evidence"
CheckText "docs/evidence/v015-p1-s6-visible-readable-evidence.md" "Add visible/readable evidence for the inert Phase 1 scaffold."
CheckText "docs/evidence/v015-p1-s6-visible-readable-evidence.md" "Scaffold status: inert-planned-only"
CheckText "docs/evidence/v015-p1-s6-visible-readable-evidence.md" "Activation status: not-started"
CheckText "docs/evidence/v015-p1-s6-visible-readable-evidence.md" "Runtime behavior changed: false"
CheckText "docs/evidence/v015-p1-s6-visible-readable-evidence.md" "Normal p1-s6 check uses the fast active-slice checker."
CheckText "docs/evidence/v015-p1-s6-visible-readable-ledger.md" "APPROVED: v015-p1-s5 is recorded."
CheckText "docs/evidence/v015-p1-s6-visible-readable-ledger.md" "Visible/readable evidence added: true"
CheckText "docs/evidence/v015-p1-s6-visible-readable-ledger.md" "Phase 1 scaffold visibility confirmed: true"
CheckText "docs/evidence/v015-p1-s6-visible-readable-ledger.md" "Visible evidence item count: 12"
CheckText "docs/evidence/v015-p1-s6-visible-readable-ledger.md" "Readability rule count: 8"
CheckText "docs/evidence/v015-p1-s6-visible-readable-ledger.md" "Expected normal result: RESULT: PASS"
CheckText "docs/maps/v015-p1-s6-visible-readable-map.md" "This map records where the Phase 1 scaffold evidence is visible and readable."
CheckText "docs/ui/v015-p1-s6-master-home-visible-readable-evidence.md" "v015 Phase 1 visible/readable evidence"
CheckText "docs/ui/v015-p1-s6-master-home-visible-readable-evidence.md" "v015-p1-s7 - Add fallback/error copy remains locked until owner approval."
CheckText "docs/smoke/v015-p1-s6-visible-readable-smoke.md" "RESULT: PASS"
CheckText "docs/progress/v015-p1-s6-evidence.md" "v015-p1-s7 - Add fallback/error copy remains locked until owner approval."
CheckText "docs/acceptance-tests/v015-p1-s6.md" "full-roadmap.json marks current slice as v015-p1-s6."
CheckText "docs/patches/v015-p1-s6-patch-readme.md" "The normal check remains short."

Write-Host ""
Write-Host "Visible current state"
CheckText "README.md" "Current phase: v015-p1 - Build/update increment"
CheckText "README.md" "Current slice: v015-p1-s6"
CheckText "README.md" "Next planned slice: v015-p1-s7 - Add fallback/error copy"
CheckText "README.md" "## v015-p1-s6 Current State"
CheckText "full-roadmap.md" "Current slice: v015-p1-s6"
CheckText "full-roadmap.md" "Next owner-gated slice: v015-p1-s7 - Add fallback/error copy"
CheckText "apps/master-system/web/routes/master/index.html" "v015 Phase 1 visible/readable evidence"
CheckText "apps/master-system/web/routes/master/index.html" "Current slice: v015-p1-s6"
CheckText "apps/master-system/web/routes/master/index.html" "Visible/readable evidence added: true"
CheckText "apps/master-system/web/routes/master/index.html" "Scaffold status: inert-planned-only"
CheckText "apps/master-system/web/routes/master/index.html" "Activation status: not-started"
CheckText "apps/master-system/web/routes/master/index.html" "Runtime behavior changed: false"
CheckText "apps/master-system/web/routes/master/index.html" "Data connection status: not-started"
CheckText "apps/master-system/web/routes/master/index.html" "v015-p1-s7 - Add fallback/error copy remains locked until owner approval."

Write-Host ""
Write-Host "Short-check continuity"
CheckPath "scripts/master_system_active_slice_check.ps1"
CheckPath "scripts/master_system_quick_check.cmd"
CheckPath "scripts/master_system_quick_check.ps1"
CheckPath "scripts/master_system_v015_p1_s6_check.cmd"
CheckPath "scripts/master_system_v015_p1_s6_check.ps1"
CheckText "scripts/master_system_v015_p1_s6_check.ps1" "active-slice validation"
CheckText "scripts/master_system_quick_check.ps1" "master_system_active_slice_check.ps1"
CheckText "docs/evidence/v015-p1-s6-visible-readable-evidence.md" "Normal p1-s6 check uses the fast active-slice checker."
CheckText "docs/evidence/v015-p1-s6-visible-readable-evidence.md" "Full cumulative audit is not the default per-slice gate."

Write-Host ""
Write-Host "Stale current-state guard"
CheckNoText "scripts/master_system_v015_p1_s6_check.ps1" "Active slice: v015-p1-s5"
CheckNoText "scripts/master_system_v015_p1_s6_check.ps1" "Last approved slice: v015-p1-s4"
CheckNoText "scripts/master_system_v015_p1_s6_check.ps1" "Next owner-gated slice: v015-p1-s6 - Add visible/readable evidence"

Write-Host ""
Write-Host "Safety boundary false flags"
CheckJsonText "full-roadmap.json" '"release_published_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"deployment_performed_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"github_push_performed_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"git_tag_created_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"runtime_route_server_api_built_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"server_process_added_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"api_listener_added_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"api_route_added_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"route_handler_added_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"command_runner_added_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"shell_runner_added_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"automation_enabled_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"live_data_connected_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"database_added_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"credentials_requested_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"secrets_stored_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"rollback_runner_built_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"rescue_runner_built_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_checker_built_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"actual_browser_automation_built_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"automatic_acceptance_approval_enabled_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"owner_gate_bypass_enabled_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"runtime_scaffold_executed_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"scaffold_activated_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"runtime_fallback_handler_built_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"automatic_error_handling_built_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"fallback_error_copy_connected_to_runtime_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"browser_fetch_call_added_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"network_call_added_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"external_script_added_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"cdn_dependency_added_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"telemetry_added_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"evidence_deleted_v015_p1_s6": false'
CheckJsonText "full-roadmap.json" '"v015_p1_s6_passing_checks_approve_next_slice": false'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
}
Write-Host ""
Write-Host "RESULT: FAIL ($issues issue(s))"
exit 1
