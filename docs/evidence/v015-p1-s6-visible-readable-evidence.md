# v015-p1-s6 Visible/Readable Evidence

Slice: v015-p1-s6
Previous approved slice: v015-p1-s5
Next owner-gated slice: v015-p1-s7 - Add fallback/error copy

## Purpose

Add visible/readable evidence for the inert Phase 1 scaffold.

## Visible State

```text
Visible/readable evidence added: true
Phase 1 scaffold visibility confirmed: true
Scaffold status: inert-planned-only
Activation status: not-started
Runtime behavior changed: false
Data connection status: not-started
Expected normal result: RESULT: PASS
```

## Visible Evidence Items

- Show current slice and purpose in plain language on the /master static page.
- Show scaffold status using direct readable text instead of hidden metadata only.
- Show activation status as not-started so the owner can verify no live behavior began.
- Show runtime behavior changed as false on the visible page.
- Show data connection status as not-started on the visible page.
- Show the normal check command and expected RESULT: PASS.
- Show that v015-p1-s7 remains locked until owner approval.
- Keep the evidence copy short enough to inspect without scrolling through generated noise.
- Mirror the visible evidence into docs/evidence and docs/ui review notes.
- Keep fallback/error-copy work deferred to v015-p1-s7.
- Keep smoke/acceptance expansion deferred to v015-p1-s8.
- Keep FAIL-result repair deferred to v015-p1-s9 only if real FAILs appear.

## Readability Rules

- Use direct slice IDs and avoid vague labels.
- Use true/false or not-started values where the owner needs proof.
- Use short sentences in the visible page panel.
- Put the normal command in visible text and matching docs.
- Avoid hiding important state only inside JSON.
- Avoid creating buttons, forms, live runners, or clickable activation controls.
- Keep owner gates explicit when referencing the next slice.
- Keep evidence readable without requiring the full cumulative smoke audit.

## Not Started Categories

- runtime route/server/API
- route handler or listener
- command runner or shell runner
- automation or background job
- live data connection
- database/schema/cache/storage write
- credential/secret/token handling
- external network integration
- release/deploy/push/tag
- live checker or UI-triggered checker
- rollback/rescue executable runner
- scaffold activation
- fallback/error runtime handling
- automatic approval or owner-gate bypass

## Boundary

This slice adds visible/readable evidence for the Phase 1 scaffold only. It does not activate the scaffold, add runtime behavior, connect live data, request credentials, run commands, enable automation, publish, deploy, push, tag, add fallback runtime handling, or bypass owner approval.

Normal p1-s6 check uses the fast active-slice checker.
Full cumulative audit is not the default per-slice gate.
Passing checks alone does not approve v015-p1-s7.
