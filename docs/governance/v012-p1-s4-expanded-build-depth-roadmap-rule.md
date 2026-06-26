# v012-p1-s4 Expanded Build-Depth Roadmap Rule

Status: v012-p1-s4 baseline

Classification: MY EYES ONLY

Audience: Thor owner/developer only

## Slice

```text
v012-p1-s4 - Adopt expanded build-depth roadmap rule
```

## Purpose

This slice adopts Thor's roadmap compromise:

Keep the original roadmap plan as the strategic spine, but expand phases and slices as needed so the roadmap builds the system instead of only defining the system.

Defining things is useful.

Defining things alone does not build the thing.

The roadmap must now support both deeper documentation/foundation and actual safe coding toward the Master System.

## Core Rule

```text
Original roadmap = strategic order
Expanded phases and slices = tactical build depth
```

The original roadmap order remains preserved.

The safety ladder remains preserved.

Dangerous work does not move earlier.

But each version may now gain extra phases and extra slices when needed to build safely at that version's allowed safety level.

## Phase Expansion Targets

```text
Documentation-only phase: 6-10 slices
Mixed documentation + static UI phase: 10-15 slices
Coding-heavy phase: 15-25+ slices
Runtime/security/automation-heavy phase: 20-40+ slices
```

These are targets, not hard limits.

A phase may be shorter if the work is simple.

A phase may be longer if the work is coding-heavy, risky, or needs more owner proof.

## Version Expansion Rule

Each roadmap version may add phases as needed.

Each phase may add slices as needed.

A version may begin safe coding before the original roadmap's later runtime phases, but only at the safety level allowed for that version.

The roadmap must not flatten the safety ladder.

The roadmap must not skip owner gates.

The roadmap must not silently turn documentation approval into runtime approval.

## v012 Safety Level

v012 / v0.1.2 may include safe visible/local/read-only/no-live-data code.

Allowed in v012:

```text
static /master page polish
static navigation cleanup
route contracts
placeholder upgrades
local-only preview screens
no-live-data UI
fixture-backed read-only cards
visual proof pages
smoke checks
visual inspection gates
rollback/rescue notes
```

Not allowed in v012 unless Thor creates a later explicit approved exception:

```text
live controls
API writes
service restart
self-healing
deployment buttons
release publication
GitHub push
Git tag creation
AI execution
automation
dangerous automation
live data writes
database writes
```

## Future Safety Ladder

```text
v012 / v0.1.2 = foundation plus safe static/read-only/no-live-data visible code
v020 / v0.2.x = read-only dashboard structures, status cards, fixture-backed or approved read-only data, server/API boundary work
v050 / v0.5.x = safe interaction controls such as approve/edit/reject/defer and decision history, still no dangerous execution
v080 / v0.8.x = alpha local link and local live-flow testing
v090 / v0.9.x = beta live opt-in testing
v130 / v1.3.x = controlled execution with preflight, canary-only actions, Thor confirmation, rollback evidence
```

## Slice Quality Rule

Every slice should do at least one of these:

```text
clarify the design
add visible code
add a test/check
reduce risk
prove behavior
create rollback/rescue evidence
lock a decision
```

A slice should not exist only as paperwork.

Documentation must support building.

Coding must remain reviewable.

## Safe Coding Pattern

Coding-heavy phases should follow this pattern:

```text
plan it
scaffold it
show it
smoke check it
visually inspect it
document what changed
lock it
```

## Build-Forward Rule

Each version should move the system forward in a visible or testable way when safely possible.

For early versions, this can mean:

```text
static pages
navigation
fixtures
read-only cards
disabled controls
local preview screens
visual proof pages
manual smoke checks
```

For later versions, this can mean:

```text
read-only server data
approved local API calls
safe decision controls
alpha links
beta opt-in flows
controlled canary execution
```

## Manifest Folder Rule

Manifest JSON files are kept under:

```text
Manifest json
```

This slice does not add a new root-level manifest JSON file.

## Not Approved By This Slice

This slice does not approve live controls.

This slice does not approve API writes.

This slice does not approve service restart.

This slice does not approve self-healing.

This slice does not approve deployment buttons.

This slice does not approve release publication.

This slice does not approve GitHub push.

This slice does not approve Git tag creation.

This slice does not approve AI execution.

This slice does not approve automation.

This slice does not approve dangerous automation.

## Not Built In This Slice

No visible-code implementation is started in this slice.

No runtime router is built in this slice.

No runtime server is built in this slice.

No API listener is built in this slice.

No API route is added in this slice.

No live data is connected in this slice.

No network call is made in this slice.

No database is built in this slice.

No auth runtime is built in this slice.

No automation is enabled in this slice.

No automation is created in this slice.

No automation is run in this slice.

No dangerous automation is built in this slice.

No AI execution is built in this slice.

No service restart is built in this slice.

No self-healing is built in this slice.

No Git tag is created in this slice.

No release is published in this slice.

No GitHub push is performed in this slice.

No deployment is performed in this slice.

## Next Step

```text
v012-p1-s5 - Map first visible-code phase candidates
```
