# Master System

MY EYES ONLY owner/developer system for the Market Manager Platform.

## What This Is

Master System is Thor's private command-and-review system for the Market Manager Platform.

It is the internal foundation for:

```text
Master Console
Dev Console
Master AI
Lab AI
local model review surfaces
edge watchdog planning
future platform operations
```

This repository is not a public app, not a customer portal, and not a production control plane yet.

## Platform Foundation Boundaries

These exact foundation boundaries are required by the v0.1 foundation checker:

```text
Master System is platform-level, not Roadside-only
Roadside Market Manager is not the whole platform
v0.1.0 is not released in this slice
The current foundation does not contain a runtime server
```

Meaning:

```text
Market Manager Platform is the overall platform family.
Roadside Market Manager is the first app inside the Market Manager Platform.
Master System is the private owner/developer-only system above individual apps.
The current v012 work is static/read-only/no-live-data foundation work only.
```

## Current Status

```text
Version track: v012 / v0.1.2
Current phase: v012-p2 - First Visible Static /master Build
Current slice: v012-p2-s14
Next planned slice: v013-p0-s1 - Confirm finish static foundation, evidence, smoke checks, rollback notes, and v0.1 lock
```

The current work is a static, read-only, no-live-data Master System page with a Phase 2 approval-lock review layer.

## Static Preview

After applying the latest patch, open this file directly in a browser:

```text
apps\master-system\web\routes\master\index.html
```

On Thor's machine, that is usually:

```text
D:\Master-System\apps\master-system\web\routes\master\index.html
```

This does not require a server.

## What Exists Now

The static `/master` page currently includes:

```text
Master System Home
MY EYES ONLY framing
static navigation preview
static empty state
fixture-backed read-only cards
disabled review-only controls
static error/offline copy
owner visual inspection checklist
static smoke check panel
static rollback notes panel
owner visual review gate
static polish pass panel
phase approval lock panel
```

## What Does Not Exist Yet

The current v012 work does not build:

```text
localhost route
runtime router
runtime server
API listener
API route
API write
command runner
live data connection
database write
enabled controls
automation
AI execution
deployment
release publication
```

## Roadmap Summary

The approved roadmap model is:

```text
Original roadmap = strategic order
Expanded phases and slices = tactical build depth
```

The active version ladder is:

```text
v012 / v0.1.2 = static visual foundation and direct file preview
v020 / v0.2.x = read-only localhost route/server boundary
v050 / v0.5.x = safe interaction controls and decision history
v080 / v0.8.x = alpha local link/live-flow testing
v090 / v0.9.x = beta opt-in live testing
v130 / v1.3.x = controlled execution with preflight/canary/rollback evidence
```

Future localhost route work is planned under:

```text
v020-p0 - Localhost Route / Server Boundary Planning
```

The first future localhost route should be:

```text
http://localhost:8000/master
```

Possible aliases after `/master` is proven:

```text
/master-home
/master-console
/dev-console
/ai-lab-boundary
```

## v011-p1-s1 README Update

The following exact phrases are preserved because the top-level v0.1 foundation checker still verifies them:

```text
Master System is Thor's private owner/developer-only command system for the Market Manager Platform
The current foundation does not contain an API listener
The current foundation does not contain AI execution
Passing checks alone does not approve work
The next phase does not begin automatically
```

These phrases are compatibility anchors for the v0.1 foundation checker. They do not change the current project state.

## Repository Layout

```text
apps/master-system/
  web/
    routes/master/index.html
    fixtures/

docs/
  roadmap/
  routes/
  progress/
  reviews/
  smoke/
  acceptance-tests/
  dev-prompts/
  releases/
  fixes/

scripts/
  master_system_*_check.cmd
  master_system_*_check.ps1

Manifest json/
  slice manifests
```

## Development Rules

Work proceeds in owner-gated slices.

Rules:

```text
No auto-commit
No auto-push
No tag creation
No release publication
No deployment
No live writes
No automation unless explicitly approved
No dangerous controls without preflight, confirmation, canary, and rollback evidence
```

Safe build pattern:

```text
plan it -> scaffold it -> show it -> smoke check it -> visually inspect it -> document what changed -> lock it
```

## How To Verify

Run the current slice checker:

```cmd
.\scripts\master_system_v012_p2_s13_check.cmd
```

Or run the broader smoke check:

```cmd
.\scripts\master_system_smoke_check.cmd
```

Expected:

```text
RESULT: PASS
```

## Source Of Truth

Primary roadmap:

```text
full-roadmap.md
full-roadmap.json
```

Slice manifests:

```text
Manifest json\
```

## Development Notes

Detailed slice history and evidence live in:

```text
full-roadmap.md
docs/progress/
docs/releases/
Manifest json/
```


## v012-p2-s11 Rollback Notes

Static rollback notes added for:

```text
apps/master-system/web/routes/master/index.html
```

Rollback notes record:

```text
docs/rollback/v012-p2-s11-master-home-rollback-notes.md
```

Current slice checker:

```cmd
.\scripts\master_system_v012_p2_s11_check.cmd
```

Mode:

```text
static-repository-note-only-no-runtime
```

Rollback/rescue notes are documentation only.

No rollback script is executed.

No automatic rollback is built.

No file overwrite is performed from the UI.

No localhost route, JavaScript, command runner, runtime server, API listener, API route, live data connection, automation, release publication, deployment, or dangerous automation is built in this slice.


## v012-p2-s12 Owner Visual Review Gate

Static owner visual review gate added for:

```text
apps/master-system/web/routes/master/index.html
```

Owner visual review gate record:

```text
docs/governance/v012-p2-s12-owner-visual-review-gate.md
```

Current slice checker:

```cmd
.\scripts\master_system_v012_p2_s13_check.cmd
```

Approval phrase:

```text
APPROVED: v012-p2-s12
```

Mode:

```text
owner-approval-gate-static-review-only-no-runtime
```

Passing checks alone does not approve this gate.

AI must not approve this gate.

Checker scripts must not approve this gate.

No localhost route, JavaScript, command runner, runtime server, API listener, API route, live data connection, automation, release publication, deployment, or dangerous automation is built in this slice.
