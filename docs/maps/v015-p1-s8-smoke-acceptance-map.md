# v015-p1-s8 Smoke/Acceptance Map

This map records where the Phase 1 smoke/acceptance check evidence is visible and documented.

## Check Targets

- README.md
- full-roadmap.md
- full-roadmap.json
- apps/master-system/web/routes/master/index.html
- docs/checks/v015-p1-s8-smoke-acceptance-checks.md
- docs/evidence/v015-p1-s8-smoke-acceptance-ledger.md
- docs/evidence/v015-p1-s8-smoke-acceptance.json
- docs/maps/v015-p1-s8-smoke-acceptance-map.md
- docs/ui/v015-p1-s8-master-home-smoke-acceptance-checks.md
- docs/reviews/v015-p1-s8-smoke-acceptance-review.md
- docs/smoke/v015-p1-s8-smoke-acceptance-smoke.md
- docs/progress/v015-p1-s8-evidence.md
- docs/acceptance-tests/v015-p1-s8.md
- docs/dev-prompts/v015-p1-s8.md
- docs/patches/v015-p1-s8-patch-readme.md
- docs/releases/v015-p1-s8-smoke-acceptance-note.md
- Manifest json/v015-p1-s8-manifest.json
- CLEANUP/changed-files-v015-p1-s8.json
- CLEANUP/PATCH-INSTRUCTIONS-v015-p1-s8.md
- CLEANUP/PATCH-README-v015-p1-s8.md
- scripts/master_system_active_slice_check.ps1
- scripts/master_system_v015_p1_s8_check.ps1
- scripts/master_system_v015_p1_s8_check.cmd
- scripts/master_system_smoke_check.ps1

## Deferred Work

- v015-p1-s9 fixes real FAIL results only if any appear.
- v015-p1-s10 adds rollback/rescue notes after owner approval.
- Browser automation and runtime runners are not part of this slice.

## Boundary

This slice adds documented smoke and acceptance checks for owner review only. It does not build browser automation, automatic acceptance approval, runtime smoke runners, live checker runners, UI-triggered checkers, runtime routes, APIs, servers, command runners, automation, live data, credential handling, deployment, release, push, tag, or owner-gate bypass.
