$ErrorActionPreference = "Stop"

Write-Host "Master System active slice check"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Write-Host "Repo root: repository root resolved from scripts directory"
Write-Host "Active slice: v014-p2-s7"
Write-Host "Last approved slice: v014-p2-s6"
Write-Host "Next owner-gated slice: v014-p3-s1 - Document checker design"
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
CheckJsonText "full-roadmap.json" '"current_linear_development_slice": "v014-p2-s7"'
CheckJsonText "full-roadmap.json" '"current_status": "v014-p2-s7 ready for Thor review"'
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p2"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p2-s7"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p2-s6"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p3-s1 - Document checker design"'
CheckJsonText "full-roadmap.json" '"v014_p2_s6_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v014_p2_complete_through": "v014-p2-s6"'
CheckJsonText "full-roadmap.json" '"v014_p2_s7_owner_evidence_gate_recorded": true'
CheckJsonText "full-roadmap.json" '"v014_p2_s7_manifest_path": "Manifest json/v014-p2-s7-manifest.json"'
CheckJsonText "full-roadmap.json" '"v014_p2_s7_changed_files_path": "CLEANUP/changed-files-v014-p2-s7.json"'
CheckJsonText "full-roadmap.json" '"v014_p2_s7_fast_active_slice_check_used": true'
CheckJsonText "full-roadmap.json" '"normal_slice_check_remains_short_v014_p2_s7": true'
CheckJsonText "full-roadmap.json" '"full_cumulative_smoke_not_default_per_slice_v014_p2_s7": true'
CheckJsonText "full-roadmap.json" '"owner_evidence_gate_result_target_v014_p2_s7": "RESULT: PASS"'
CheckJsonText "full-roadmap.json" '"owner_evidence_gate_issue_count_v014_p2_s7": 0'
CheckJsonText "full-roadmap.json" '"owner_evidence_gate_item_count_v014_p2_s7": 12'
CheckJsonText "full-roadmap.json" '"local_owner_evidence_gate_rerun_required_v014_p2_s7": true'
CheckJsonText "full-roadmap.json" '"sandbox_power_shell_unavailable_v014_p2_s7": true'
CheckJsonText "full-roadmap.json" '"sandbox_checker_emulation_passed_v014_p2_s7": true'
CheckJsonText "full-roadmap.json" '"passing_checks_approve_owner_gate_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"phase3_s1_started_automatically_v014_p2_s7": false'

Write-Host ""
Write-Host "Current-slice artifacts"
CheckPath "docs/ui/v014-p2-s7-master-home-owner-evidence-gate.md"
CheckPath "docs/evidence/v014-p2-s7-owner-evidence-ledger.md"
CheckPath "docs/reviews/v014-p2-s7-owner-evidence-review.md"
CheckPath "docs/smoke/v014-p2-s7-owner-evidence-smoke.md"
CheckPath "docs/progress/v014-p2-s7-evidence.md"
CheckPath "docs/acceptance-tests/v014-p2-s7.md"
CheckPath "docs/dev-prompts/v014-p2-s7.md"
CheckPath "docs/patches/v014-p2-s7-patch-readme.md"
CheckPath "docs/ui/v014-p2-s7-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v014-p2-s7-manifest.json"
CheckPath "CLEANUP/PATCH-INSTRUCTIONS-v014-p2-s7.md"
CheckPath "CLEANUP/PATCH-README-v014-p2-s7.md"
CheckPath "CLEANUP/changed-files-v014-p2-s7.json"
CheckNotPath "v014-p2-s7-manifest.json"
CheckJsonValid "Manifest json/v014-p2-s7-manifest.json"
CheckJsonValid "CLEANUP/changed-files-v014-p2-s7.json"

Write-Host ""
Write-Host "Owner evidence gate evidence"
CheckPath "scripts/master_system_active_slice_check.ps1"
CheckPath "scripts/master_system_quick_check.cmd"
CheckPath "scripts/master_system_quick_check.ps1"
CheckPath "scripts/master_system_v014_p2_s7_check.cmd"
CheckPath "scripts/master_system_v014_p2_s7_check.ps1"
CheckText "scripts/master_system_v014_p2_s7_check.ps1" "active-slice validation"
CheckText "scripts/master_system_quick_check.ps1" "master_system_active_slice_check.ps1"
CheckText "docs/smoke/v014-p2-s7-owner-evidence-smoke.md" "RESULT: PASS"
CheckText "docs/smoke/v014-p2-s7-owner-evidence-smoke.md" "Owner evidence gate item count: 12"
CheckText "docs/evidence/v014-p2-s7-owner-evidence-ledger.md" "Smoke-check run evidence: recorded"
CheckText "docs/evidence/v014-p2-s7-owner-evidence-ledger.md" "Sandbox checker-emulation passed: true"
CheckText "docs/progress/v014-p2-s7-evidence.md" "v014-p3-s1 remains locked"
CheckText "docs/acceptance-tests/v014-p2-s7.md" "The owner evidence gate records 12 evidence items."
CheckText "docs/patches/v014-p2-s7-patch-readme.md" "does not start v014-p3-s1"

Write-Host ""
Write-Host "Visible current state"
CheckText "README.md" "Current phase: v014-p2 - Acceptance evidence"
CheckText "README.md" "Current slice: v014-p2-s7"
CheckText "README.md" "Next planned slice: v014-p3-s1 - Document checker design"
CheckText "README.md" "## v014-p2-s7 Current State"
CheckText "full-roadmap.md" "Current slice: v014-p2-s7"
CheckText "full-roadmap.md" "Next owner-gated slice: v014-p3-s1 - Document checker design"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 2 owner evidence gate"
CheckText "apps/master-system/web/routes/master/index.html" "Owner evidence gate items recorded:"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p3-s1 started automatically:"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 3 remains locked until owner approval."

Write-Host ""
Write-Host "Phase 2 evidence continuity"
CheckPath "docs/smoke/v014-p2-s1-smoke-check-run.md"
CheckPath "docs/evidence/v014-p2-s2-fail-results-ledger.md"
CheckPath "docs/smoke/v014-p2-s3-smoke-log.md"
CheckPath "docs/acceptance-tests/v014-p2-s4.md"
CheckPath "docs/releases/v014-p2-s5-release-note.md"
CheckPath "Manifest json/v014-p2-s6-manifest.json"
CheckPath "CLEANUP/changed-files-v014-p2-s6.json"

Write-Host ""
Write-Host "Stale current-state guard"
CheckNoText "scripts/master_system_v014_p2_s7_check.ps1" "Active slice: v014-p2-s6"
CheckNoText "scripts/master_system_v014_p2_s7_check.ps1" "Last approved slice: v014-p2-s5"
CheckNoText "scripts/master_system_v014_p2_s7_check.ps1" "Next owner-gated slice: v014-p2-s7 - Owner evidence gate"

Write-Host ""
Write-Host "Safety boundary"
CheckJsonText "full-roadmap.json" '"release_published_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"deployment_performed_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"github_push_performed_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"git_tag_created_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"release_package_built_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"release_artifact_uploaded_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"phase3_started_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_checker_built_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"checker_log_parser_built_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"runtime_log_writer_built_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"smoke_log_auto_import_built_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"runtime_file_rewrite_built_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"runtime_route_server_api_built_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"api_route_added_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"command_runner_added_v014_p2_s7": false'
CheckJsonText "full-roadmap.json" '"automation_enabled_v014_p2_s7": false'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
}

Write-Host ""
Write-Host "RESULT: FAIL ($issues issue(s))"
exit 1
