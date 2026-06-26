# v012-p1-s5 First Visible-Code Phase Candidates

Status: v012-p1-s5 baseline

Classification: MY EYES ONLY

Audience: Thor owner/developer only

## Slice

```text
v012-p1-s5 - Map first visible-code phase candidates
```

## Purpose

This slice maps the first safe visible-code phase candidates after adopting the expanded build-depth roadmap rule.

This slice points the roadmap toward building the thing.

This slice still does not implement visible code.

This slice still does not start runtime work.

This slice still does not add API routes.

## Current Decision

The original roadmap remains the strategic spine.

Expanded phases and slices provide tactical build depth.

The next safe build direction should be a v012-safe visible-code phase.

## Recommended First Visible-Code Phase

```text
v012-p2 - First Visible Static /master Build
```

## Recommended First Visible-Code Slice

```text
v012-p2-s1 - First visible-code phase plan
```

## Why This Is Safe

v012 allows:

```text
static /master page polish
static navigation cleanup
local-only preview behavior
fixture-backed read-only cards
disabled controls
empty states
error states
visual proof pages
smoke checks
visual inspection gates
rollback notes
```

v012 does not allow:

```text
live controls
API writes
runtime server
API listener
live data connection
database writes
auth runtime
automation
AI execution
service restart
self-healing
deployment
release publication
Git tag creation
GitHub push
dangerous automation
```

## Candidate Phase A

```text
v012-p2 - First Visible Static /master Build
```

Purpose:

```text
Make the Master System visibly real with static/local/no-live-data pages.
```

Target slice count:

```text
10-15 slices
```

Draft slices:

```text
v012-p2-s1 - First visible-code phase plan
v012-p2-s2 - Choose first /master screen target
v012-p2-s3 - Add static screen scaffold
v012-p2-s4 - Add navigation entry
v012-p2-s5 - Add empty state
v012-p2-s6 - Add fixture-backed read-only cards
v012-p2-s7 - Add disabled controls
v012-p2-s8 - Add error/offline copy
v012-p2-s9 - Add visual inspection checklist
v012-p2-s10 - Add smoke checks
v012-p2-s11 - Add rollback notes
v012-p2-s12 - Owner visual review gate
v012-p2-s13 - Polish pass
v012-p2-s14 - Phase approval lock
```

## Candidate Phase B

```text
v012-p3 - Read-only Fixture Dashboard Cards
```

Purpose:

```text
Start making the dashboard feel alive with fixture-backed cards, not live data.
```

Allowed:

```text
fixture JSON
read-only cards
static status labels
local-only sample values
visual checks
smoke checks
```

Blocked:

```text
live API calls
database reads
database writes
AI execution
automation
live control actions
```

## Candidate Phase C

```text
v012-p4 - Disabled Control Surfaces
```

Purpose:

```text
Design and visually test control layouts while all controls remain disabled.
```

Allowed:

```text
disabled buttons
warning copy
review-only control panels
no-live-action states
owner approval warnings
```

Blocked:

```text
enabled controls
service restart
self-healing
deployment
release publication
GitHub push
API writes
automation
```

## Recommended Next Move

After this slice is approved, lock v012-p1 with:

```text
v012-p1-s6 - Phase 1 approval lock
```

Then Thor can approve the next phase:

```text
v012-p2-s1 - First visible-code phase plan
```

## Manifest Folder Rule

Manifest JSON files are kept under:

```text
Manifest json
```

This slice does not add a new root-level manifest JSON file.

## Not Built In This Slice

No visible-code implementation is started in this slice.

No runtime router is built in this slice.

No runtime server is built in this slice.

No API listener is built in this slice.

No API route is added in this slice.

No live data is connected in this slice.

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
v012-p1-s6 - Phase 1 approval lock
```
