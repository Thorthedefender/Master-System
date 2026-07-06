# v015-p2-s1 — Required Checks Map

This map records the Phase 2 required-checks inventory and where each check family will be handled.

## Phase 2 Slice Map

- v015-p2-s1 lists the required checks.
- v015-p2-s2 adds docs existence checks.
- v015-p2-s3 adds route/file existence checks.
- v015-p2-s4 adds required text checks.
- v015-p2-s5 adds JSON validity checks.
- v015-p2-s6 runs smoke checks.
- v015-p2-s7 fixes any FAIL results.
- v015-p2-s8 records the evidence log.
- v015-p2-s9 presents the owner evidence review gate.

## Evidence Targets

- README.md
- full-roadmap.md
- full-roadmap.json
- apps/master-system/web/routes/master/index.html
- docs/checks/v015-p2-s1-required-checks-list.md
- docs/evidence/v015-p2-s1-required-checks-ledger.md
- docs/evidence/v015-p2-s1-required-checks.json
- docs/maps/v015-p2-s1-required-checks-map.md
- docs/ui/v015-p2-s1-master-home-required-checks.md
- docs/reviews/v015-p2-s1-required-checks-review.md
- docs/smoke/v015-p2-s1-required-checks-smoke.md
- docs/progress/v015-p2-s1-evidence.md
- docs/acceptance-tests/v015-p2-s1.md
- docs/dev-prompts/v015-p2-s1.md
- docs/patches/v015-p2-s1-patch-readme.md
- docs/releases/v015-p2-s1-required-checks-note.md
- Manifest json/v015-p2-s1-manifest.json
- CLEANUP/changed-files-v015-p2-s1.json
- CLEANUP/PATCH-INSTRUCTIONS-v015-p2-s1.md
- CLEANUP/PATCH-README-v015-p2-s1.md
- scripts/master_system_active_slice_check.ps1
- scripts/master_system_v015_p2_s1_check.ps1
- scripts/master_system_v015_p2_s1_check.cmd

## Route Boundary

Only the static /master page receives a readable required-checks list panel. No runtime route, API, server, command runner, live checker, automation, browser automation, release, deploy, push, tag, or data connection is added.
