# v015-p1-s3 Not-Allowed Work Definition

Slice: v015-p1-s3
Previous approved slice: v015-p1-s2
Next owner-gated slice: v015-p1-s4 - Map affected files/routes/docs

## Purpose

Define explicit not-allowed work before mapping affected files/routes/docs.

## Not-Allowed Work Items

- Do not add a runtime route, server process, API listener, route handler, websocket, webhook, queue worker, scheduler, or background job.
- Do not add a command runner, shell runner, script runner, task runner, rollback runner, rescue runner, or automatic fix runner.
- Do not connect live data, production data, customer data, vendor data, supplier data, payment data, device data, monitoring data, or external service data.
- Do not add a database, migration, schema write, seed write, cache write, storage writer, or any live mutation path.
- Do not request, store, parse, print, transmit, or scaffold credential, token, secret, private-key, session, cookie, or environment secret handling.
- Do not publish a release, deploy anything, push to GitHub, create a Git tag, upload an artifact, or mark this as production-ready.
- Do not make the /master static page approving, clickable for operations, connected to a runner, or able to trigger checks.
- Do not add live checker runners, UI-triggered checker execution, browser automation, runtime smoke runners, or automatic acceptance approval.
- Do not add autonomous Master AI action, Lab AI action, local model action, approval queue action, or any outside-user control path.
- Do not weaken safety, privacy, owner-only access, private-by-default rules, or the direct-file/read-only boundary.
- Do not add integrations for cloud services, notifications, devices, monitoring, network discovery, or external platforms.
- Do not start the next slice automatically, bypass owner approval, or treat passing checks as approval.
- Do not convert rollback/rescue notes into executable recovery behavior without a future owner-approved slice.
- Do not add live fallback/error handling, runtime overlays, toast notifications, modal handlers, or API/server error handlers.
- Do not introduce new public-facing, customer-facing, vendor-facing, supplier-facing, employee-facing, or outside-user UI flows.
- Do not add payment, order, inventory, account, auth, or operational control behavior.
- Do not add browser fetch calls, network calls, external scripts, CDN dependencies, telemetry, analytics, or tracking.
- Do not remove existing evidence, roadmap history, manifests, cleanup ledgers, rollback notes, rescue notes, smoke checks, or owner-gate records.
- Do not replace the short active-slice checker with the full cumulative audit as the default per-slice gate.
- Do not make Phase 1 scaffolds executable, connected, live, hidden, or self-activating.

## Not-Allowed Categories

- runtime route/server/API
- command runner
- automation
- live data
- database or storage mutation
- credential or secret handling
- release/deploy/push/tag
- live checker or UI-triggered checker
- browser automation or automatic acceptance
- owner-gate bypass
- autonomous AI action
- outside-user control path
- external integration
- security weakening
- runtime rollback/rescue
- runtime fallback/error handling
- public/operational user flow
- payment/order/inventory/auth behavior
- network/CDN/telemetry calls
- evidence deletion or history rewrite

## Allowed Static Work

- static documentation
- roadmap metadata
- manifest metadata
- cleanup ledger
- static /master text panel
- direct-file visual evidence
- acceptance criteria text
- smoke-check evidence text
- owner-gated planning notes
- short active-slice checker updates

## Result Target

RESULT: PASS

## Boundary

Phase 1 not-allowed work is defined as explicit guardrails only; this slice does not add runtime behavior, live data, runners, automation, release actions, deployment actions, or owner-gate bypass.

Normal p1-s3 check uses the fast active-slice checker.
Full cumulative audit is not the default per-slice gate.
Passing checks alone does not approve v015-p1-s4.
