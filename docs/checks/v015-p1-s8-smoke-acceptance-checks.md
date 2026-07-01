# v015-p1-s8 Smoke/Acceptance Checks

Slice: v015-p1-s8
Previous approved slice: v015-p1-s7
Next owner-gated slice: v015-p1-s9 - Fix any FAIL results

## Purpose

Add documented smoke and acceptance checks for owner review only.

## Smoke Checks

- Roadmap JSON is valid and points to v015-p1-s8.
- Roadmap JSON records APPROVED: v015-p1-s7.
- README current state points to v015-p1-s8.
- full-roadmap.md current state points to v015-p1-s8.
- /master contains the v015 Phase 1 smoke/acceptance checks panel.
- Smoke evidence markdown exists and is readable.
- Acceptance-test markdown exists and is readable.
- Smoke/acceptance descriptor JSON is valid.
- Changed-files JSON is valid.
- Manifest JSON is valid.
- Normal checker command is present.
- Normal checker uses active-slice validation only.
- Full cumulative audit remains optional only.
- Safety false flags remain false.
- v015-p1-s9 remains locked until owner approval.

## Acceptance Checks

- Current slice is v015-p1-s8.
- Last approved slice is v015-p1-s7.
- Next slice is v015-p1-s9 - Fix any FAIL results.
- Smoke check count is 15.
- Acceptance check count is 16.
- Check target count is 24.
- Not-started category count is 15.
- Smoke/acceptance checks are documented only.
- No browser automation is built.
- No automatic acceptance approval is built.
- No runtime smoke runner is built.
- No live checker runner is built.
- No UI-triggered checker is built.
- No runtime route/API/server is added.
- Passing checks do not approve the next slice.
- RESULT: PASS is the expected local result.

## Not Started Categories

- browser automation
- automatic acceptance approval
- runtime smoke runner
- runtime acceptance runner
- live checker runner
- UI-triggered checker
- runtime route/server/API
- command runner or shell runner
- automation or background job
- live data connection
- database/schema/cache/storage write
- credential/secret/token handling
- external network integration
- release/deploy/push/tag
- owner-gate bypass

## Boundary

This slice adds documented smoke and acceptance checks for owner review only. It does not build browser automation, automatic acceptance approval, runtime smoke runners, live checker runners, UI-triggered checkers, runtime routes, APIs, servers, command runners, automation, live data, credential handling, deployment, release, push, tag, or owner-gate bypass.

Normal p1-s8 check uses the fast active-slice checker.
Full cumulative audit is not the default per-slice gate.
Passing checks alone does not approve v015-p1-s9.
