# v015-p2-s6 — Smoke Check Run

## Purpose

Record the Phase 2 smoke-check run evidence after APPROVED: v015-p2-s5.

## Result

Smoke checks: 20
Smoke groups: 12
Smoke rules: 10
Smoke targets: 19
Expected normal result: RESULT: PASS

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
## Smoke Groups

- current-state metadata
- owner approval continuity
- next-slice lock continuity
- static /master preview
- required docs existence
- required text evidence
- current JSON validity
- prior Phase 2 evidence continuity
- short-check continuity
- optional cumulative audit boundary
- not-started safety flags
- owner rerun evidence
## Smoke Rules

- Smoke-check evidence is recorded as static repository evidence only.
- The owner-run .cmd check is the local proof path; no live runner is created.
- Do not start a server, API, listener, route handler, browser, watcher, or background job.
- Do not connect live data, databases, credentials, tokens, network services, or external URLs.
- Do not approve p2-s7 automatically from a PASS result.
- Keep p2-s7 locked until Thor approval.
- Keep the normal check on the active-slice checker path only.
- Keep the full cumulative audit optional and not the default per-slice gate.
- Treat FAIL output as owner-visible evidence for the p2-s7 fix slice if it occurs.
- Do not release, deploy, push, tag, or bypass owner gates.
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
## Short checker path

Normal p2-s6 check uses the fast active-slice checker.
Full cumulative audit is not the default per-slice gate.
The optional full cumulative audit is retained for intentional deep review only.

## Boundary

This smoke-check run slice records static evidence only. It does not implement a runtime smoke runner, runtime acceptance runner, live checker runner, UI-triggered checker, browser automation, command runner, route/API/server, automation, live data, database behavior, credential handling, release, deploy, push, tag, automatic approval, or owner-gate bypass.
