# v015-p2-s1 — Required Checks List

## Purpose

Record the required checks for v015 Phase 2 after APPROVED: v015-p1-s12.

## Result

Required checks: 18
Check groups: 12
Phase 2 slice map items: 9
Expected normal result: RESULT: PASS

## Required Checks

- Confirm APPROVED: v015-p1-s12 is recorded before Phase 2 starts.
- Confirm v015 Phase 1 is owner-approved and locked before Phase 2 starts.
- Confirm current slice metadata points to v015-p2-s1.
- Confirm next owner-gated slice remains v015-p2-s2 - Add docs existence checks.
- Confirm required documentation existence checks are listed for p2-s2.
- Confirm required route and file existence checks are listed for p2-s3.
- Confirm required text checks are listed for p2-s4.
- Confirm required JSON validity checks are listed for p2-s5.
- Confirm smoke run evidence requirements are listed for p2-s6.
- Confirm FAIL-result repair requirements are listed for p2-s7.
- Confirm evidence-log requirements are listed for p2-s8.
- Confirm owner evidence review gate requirements are listed for p2-s9.
- Confirm normal per-slice validation remains on the fast active-slice checker.
- Confirm full cumulative audit remains optional for intentional deep review only.
- Confirm safety boundary false flags remain false.
- Confirm no runtime route, API, server, command runner, automation, or live checker is added.
- Confirm no live data, database writes, credential handling, release, deploy, push, or tag is added.
- Confirm p2-s2 does not start automatically.

## Check Groups

- metadata checks
- documentation existence checks
- route and file existence checks
- required text checks
- JSON validity checks
- smoke evidence checks
- FAIL-result review checks
- evidence log checks
- owner gate checks
- safety boundary false-flag checks
- short-check continuity checks
- stale current-state guard checks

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

## Short checker path

Normal p2-s1 check uses the fast active-slice checker.
Full cumulative audit is not the default per-slice gate.
The optional full cumulative audit is retained for intentional deep review only.

## Boundary

This required-checks list is static governance evidence only. It does not implement runtime check execution, live checker execution, UI-triggered checks, browser automation, command runners, routes, APIs, servers, automation, live data, database behavior, credential handling, release, deploy, push, tag, automatic approval, or owner-gate bypass.
