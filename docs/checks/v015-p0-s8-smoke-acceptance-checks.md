# v015-p0-s8 Smoke/Acceptance Checks

Status: ready for Thor review

Owner approval recorded: APPROVED: v015-p0-s7

Current slice: v015-p0-s8

Next owner-gated slice: v015-p0-s9 - Fix any FAIL results

## Purpose

This slice adds static smoke and acceptance checks for the v015 Phase 0 planning/scaffold track.

The checks are evidence and owner-review criteria only. They do not add runtime browser automation, a live checker runner, a UI-triggered checker, a runtime server, an API route, a command runner, automation, live data, database access, network integration, credential handling, release, deploy, push, tag, rollback runner, rescue runner, or automatic fix runner.

## Smoke Checks

- Validate full-roadmap.json is valid JSON and identifies v015-p0-s8 as the active slice.
- Validate last_approved_slice records v015-p0-s7.
- Validate next_slice remains v015-p0-s9 - Fix any FAIL results.
- Validate the v015-p0-s8 smoke/acceptance docs exist.
- Validate the v015-p0-s8 descriptor JSON exists and parses.
- Validate the patch manifest exists under Manifest json.
- Validate the changed-files manifest exists under CLEANUP.
- Validate README.md shows the current slice and next planned slice.
- Validate full-roadmap.md shows the current slice and next owner-gated slice.
- Validate /master contains the static smoke/acceptance checks panel.
- Validate the normal checker remains the short active-slice checker.
- Validate full cumulative smoke audit remains optional deep review only.
- Validate release/deploy/push/tag flags remain false.
- Validate runtime, API, command, automation, live-data, database, network, credential, and runner flags remain false.

## Acceptance Checks

- Owner can open /master directly as a static file.
- Owner can see v015 Phase 0 smoke/acceptance checks panel.
- Owner can see the current slice listed as v015-p0-s8.
- Owner can see the next owner-gated slice remains v015-p0-s9 - Fix any FAIL results.
- Owner can see that passing checks alone does not approve the next slice.
- Owner can see that the normal command is master_system_v015_p0_s8_check.cmd.
- Owner can see RESULT: PASS as the expected short-check result.
- Owner can see the full cumulative audit is optional deep review only.
- Owner can see smoke checks are static validation checks, not runtime execution.
- Owner can see acceptance checks are owner-review criteria, not automatic approval.
- Owner can confirm no runtime route/server/API was added.
- Owner can confirm no command runner, shell runner, or script runner was added.
- Owner can confirm no live data, database, network, or credential integration was added.
- Owner can confirm no live checker runner or UI-triggered checker was added.
- Owner can confirm no rollback/rescue/fix runner was added.
- Owner can explicitly approve v015-p0-s8 before v015-p0-s9 begins.

## Check Targets

- full-roadmap.json
- full-roadmap.md
- README.md
- apps/master-system/web/routes/master/index.html
- docs/checks/v015-p0-s8-smoke-acceptance-checks.md
- docs/evidence/v015-p0-s8-smoke-acceptance-ledger.md
- docs/planning/v015-p0-s8-smoke-acceptance-map.md
- docs/planning/v015-p0-s8-smoke-acceptance-checks.json
- docs/ui/v015-p0-s8-master-home-smoke-acceptance-checks.md
- docs/reviews/v015-p0-s8-smoke-acceptance-review.md
- docs/smoke/v015-p0-s8-smoke-acceptance-checks-smoke.md
- docs/progress/v015-p0-s8-evidence.md
- docs/acceptance-tests/v015-p0-s8.md
- docs/dev-prompts/v015-p0-s8.md
- docs/patches/v015-p0-s8-patch-readme.md
- docs/releases/v015-p0-s8-smoke-acceptance-note.md
- Manifest json/v015-p0-s8-manifest.json
- CLEANUP/changed-files-v015-p0-s8.json
- CLEANUP/PATCH-INSTRUCTIONS-v015-p0-s8.md
- CLEANUP/PATCH-README-v015-p0-s8.md
- scripts/master_system_active_slice_check.ps1
- scripts/master_system_v015_p0_s8_check.ps1
- scripts/master_system_v015_p0_s8_check.cmd

## Explicitly Not Started

- runtime route/server/API
- command runner or shell runner
- automation, scheduler, worker, or queue
- database, migration, schema write, seed write, or cache write
- network integration or external service dependency
- credential or secret handling
- release publish, deploy, push, or tag
- live checker runner or UI-triggered checker
- rollback/rescue/fix runner
- live data or operational control
- actual browser automation or runtime smoke runner
- automatic acceptance approval or owner gate bypass

## Checker Decision

Normal v015-p0-s8 check uses the fast active-slice checker.

Full cumulative audit is retained for intentional deep review only.

Passing checks alone does not approve v015-p0-s8.

Thor must approve with: APPROVED: v015-p0-s8.

## Next Locked Candidate

v015-p0-s9 - Fix any FAIL results

v015-p0-s9 does not begin automatically.
