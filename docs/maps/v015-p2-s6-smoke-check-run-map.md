# v015-p2-s6 — Smoke Check Run Map

This map records static smoke-check run targets for Phase 2.

## Smoke Checks

- Roadmap JSON records current slice v015-p2-s6 and previous approval v015-p2-s5.
- Roadmap JSON records next owner-gated slice v015-p2-s7 - Fix any FAIL results.
- README shows the current Phase 2 smoke-check run state.
- full-roadmap.md shows the current Phase 2 smoke-check run state.
- /master static page shows the v015 Phase 2 smoke-check run panel.
- Current slice check document exists and states RESULT: PASS.
- Current slice evidence ledger exists and records smoke checks run as static evidence.
- Current slice smoke result document exists and states the local expected result.
- Current slice acceptance checklist exists and keeps p2-s7 locked.
- Current slice dev prompt exists and forbids runtime smoke runner work.
- Current manifest JSON exists and parses as JSON.
- Current changed-files JSON exists and parses as JSON.
- Current evidence descriptor JSON exists and parses as JSON.
- Prior Phase 2 p2-s1 through p2-s5 evidence files remain present.
- Normal slice check uses master_system_active_slice_check.ps1.
- Full cumulative smoke audit remains optional deep review only.
- Runtime smoke runner remains false.
- Live checker runner remains false.
- UI-triggered checker remains false.
- Release, deploy, push, tag, automation, live data, and owner-gate bypass remain false.
## Smoke Targets

- full-roadmap.json
- README.md
- full-roadmap.md
- apps/master-system/web/routes/master/index.html
- docs/checks/v015-p2-s6-smoke-check-run.md
- docs/evidence/v015-p2-s6-smoke-check-run-ledger.md
- docs/evidence/v015-p2-s6-smoke-check-run.json
- docs/maps/v015-p2-s6-smoke-check-run-map.md
- docs/ui/v015-p2-s6-master-home-smoke-check-run.md
- docs/reviews/v015-p2-s6-smoke-check-run-review.md
- docs/smoke/v015-p2-s6-smoke-check-run-smoke.md
- docs/progress/v015-p2-s6-evidence.md
- docs/acceptance-tests/v015-p2-s6.md
- docs/dev-prompts/v015-p2-s6.md
- Manifest json/v015-p2-s6-manifest.json
- CLEANUP/changed-files-v015-p2-s6.json
- scripts/master_system_active_slice_check.ps1
- scripts/master_system_v015_p2_s6_check.ps1
- scripts/master_system_v015_p2_s6_check.cmd
## Prior Phase 2 Targets

- docs/checks/v015-p2-s1-required-checks-list.md
- docs/checks/v015-p2-s2-docs-existence-checks.md
- docs/checks/v015-p2-s3-route-file-existence-checks.md
- docs/checks/v015-p2-s4-required-text-checks.md
- docs/checks/v015-p2-s5-json-validity-checks.md
- Manifest json/v015-p2-s5-manifest.json
- CLEANUP/changed-files-v015-p2-s5.json
- docs/evidence/v015-p2-s5-json-validity-checks.json
## Evidence Targets

- full-roadmap.json
- README.md
- full-roadmap.md
- apps/master-system/web/routes/master/index.html
- docs/checks/v015-p2-s6-smoke-check-run.md
- docs/evidence/v015-p2-s6-smoke-check-run-ledger.md
- docs/evidence/v015-p2-s6-smoke-check-run.json
- docs/maps/v015-p2-s6-smoke-check-run-map.md
- docs/ui/v015-p2-s6-master-home-smoke-check-run.md
- docs/reviews/v015-p2-s6-smoke-check-run-review.md
- docs/smoke/v015-p2-s6-smoke-check-run-smoke.md
- docs/progress/v015-p2-s6-evidence.md
- docs/acceptance-tests/v015-p2-s6.md
- docs/dev-prompts/v015-p2-s6.md
- Manifest json/v015-p2-s6-manifest.json
- CLEANUP/changed-files-v015-p2-s6.json
- scripts/master_system_active_slice_check.ps1
- scripts/master_system_v015_p2_s6_check.ps1
- scripts/master_system_v015_p2_s6_check.cmd
- docs/checks/v015-p2-s1-required-checks-list.md
- docs/checks/v015-p2-s2-docs-existence-checks.md
- docs/checks/v015-p2-s3-route-file-existence-checks.md
- docs/checks/v015-p2-s4-required-text-checks.md
- docs/checks/v015-p2-s5-json-validity-checks.md
- Manifest json/v015-p2-s5-manifest.json
- CLEANUP/changed-files-v015-p2-s5.json
- docs/evidence/v015-p2-s5-json-validity-checks.json
- docs/patches/v015-p2-s6-patch-readme.md
- docs/releases/v015-p2-s6-smoke-check-run-note.md
- CLEANUP/PATCH-INSTRUCTIONS-v015-p2-s6.md
- CLEANUP/PATCH-README-v015-p2-s6.md
- docs/ui/v015-p2-s6-master-home-previous-index-snapshot.html.txt
## Boundary

Only the static /master page receives a readable smoke-check run panel. No runtime smoke runner, API, server, command runner, live checker, browser automation, release, deploy, push, tag, or data connection is added.
