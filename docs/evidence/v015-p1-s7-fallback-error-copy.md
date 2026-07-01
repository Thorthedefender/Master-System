# v015-p1-s7 Fallback/Error Copy

Slice: v015-p1-s7
Previous approved slice: v015-p1-s6
Next owner-gated slice: v015-p1-s8 - Add smoke/acceptance checks

## Purpose

Add static fallback/error copy for owner review.

## Fallback/Error Copy State

```text
Fallback/error copy added: true
Runtime fallback handler status: not-started
Automatic error handling built: false
Runtime behavior changed: false
Data connection status: not-started
Expected normal result: RESULT: PASS
```

## Fallback Copy Items

- Use plain copy that says the scaffold is not active yet.
- Use plain copy that says runtime fallback handling is not built yet.
- Use owner-facing copy for missing future evidence without implying failure.
- Use owner-facing copy for deferred smoke/acceptance checks.
- Use owner-facing copy for deferred FAIL-result repair.
- Use owner-facing copy for unavailable live data that says no live data is connected.
- Use owner-facing copy for unavailable runtime routes that says no runtime route exists.
- Use owner-facing copy for unavailable command runners that says no command runner exists.
- Use owner-facing copy for unavailable automation that says no automation is enabled.
- Use owner-facing copy for unavailable rollback/rescue runners that says notes only, no runner.
- Use owner-facing copy for the next locked slice.
- Keep fallback/error copy static, readable, and non-clickable.

## Error Copy Rules

- Do not describe a deferred slice as failed.
- Do not imply a live route or server exists.
- Do not imply data is missing because of a runtime outage.
- Do not ask for credentials, tokens, or network access.
- Do not provide a button, form, runner, or automation hook.
- Do not hide owner-gate state inside JSON only.
- Use direct true/false/not-started labels where possible.
- Point owner review to the short active-slice command.
- Keep the full cumulative audit optional only.
- Keep future repair language limited to real FAIL results if they appear.

## Not Started Categories

- runtime fallback handler
- automatic error handling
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
- automatic approval or owner-gate bypass

## Boundary

This slice adds static fallback/error copy for owner review only. It does not build runtime fallback handling, automatic error handling, a server route, an API, a command runner, automation, live data, credentials, rollback/rescue runners, deployment, release, push, tag, or owner-gate bypass.

Normal p1-s7 check uses the fast active-slice checker.
Full cumulative audit is not the default per-slice gate.
Passing checks alone does not approve v015-p1-s8.
