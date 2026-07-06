# v015-p1-s2 Safety Boundary Definition

Slice: v015-p1-s2
Previous approved slice: v015-p1-s1
Next owner-gated slice: v015-p1-s3 - Define not-allowed work

## Purpose

Define the Phase 1 safety boundary before any later scaffold/build increment may continue.

## Safety Boundary Items

- Phase 1 may only add static, owner-reviewable planning or scaffold evidence until a later owner-approved slice explicitly starts executable behavior.
- The /master page remains a static direct-file preview; it must not become a runtime server page in this slice.
- Any scaffold added in Phase 1 must be inert by default and readable without credentials or live data.
- No command runner, shell runner, script runner, rollback runner, rescue runner, or automatic fix runner may be created.
- No API listener, route handler, websocket, webhook, queue worker, scheduler, or background job may be added.
- No database, migration, schema write, seed write, cache write, or live storage mutation may be added.
- No production, customer, vendor, supplier, payment, credential, token, or private-key data may be requested, stored, or processed.
- No release, deploy, GitHub push, Git tag, package publish, or artifact upload may happen inside the patch.
- No live checker runner, UI-triggered checker, browser automation, or automatic acceptance approval may be added.
- No autonomous Master AI, Lab AI, local model, or approval queue action may be enabled.
- No outside-user control path, operational control path, or platform-control behavior may be added.
- No external cloud service, notification integration, device integration, or monitoring integration may be introduced.
- No security boundary may be weakened for convenience.
- Passing checks do not approve the slice and do not unlock the next slice.
- Thor approval remains the only gate that may move v015-p1-s2 to approved and unlock v015-p1-s3.
- The full cumulative audit remains optional deep review only, not the default per-slice gate.
- The normal per-slice command must remain short through active-slice validation.
- Rollback and rescue material remains documentation only unless a future owner-approved slice explicitly authorizes executable recovery behavior.
- Phase 1 safety boundary evidence must be visible in README, full-roadmap, /master, and dedicated docs.
- If a future slice needs live behavior, it must be mapped, reviewed, checked, and owner-approved before implementation.

## Not-Allowed Categories

- runtime route/server/API
- command runner
- automation
- live data
- database
- network integration
- credential handling
- release publish
- deployment
- GitHub push/tag
- live checker runner
- UI-triggered checker
- rollback/rescue runner
- automatic recovery
- browser automation
- automatic acceptance approval
- owner-gate bypass
- autonomous AI action

## Result Target

RESULT: PASS

## Boundary

No runtime route/server/API, command runner, automation, live data, database, network integration, credential handling, release publish, deploy, push, tag, live checker runner, UI-triggered checker, rollback runner, rescue runner, automatic recovery, browser automation, automatic approval, autonomous AI action, or owner-gate bypass is added.

Normal p1-s2 check uses the fast active-slice checker.
Full cumulative audit is not the default per-slice gate.
Passing checks alone does not approve v015-p1-s3.
