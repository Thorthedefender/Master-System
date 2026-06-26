# v012-p2-s1 First Visible-Code Phase Plan

Status: v012-p2-s1 baseline

Classification: MY EYES ONLY

Audience: Thor owner/developer only

## Slice

```text
v012-p2-s1 - First visible-code phase plan
```

## Purpose

This slice opens the first build-focused visible-code phase for v012.

This is the transition from only defining the system toward safely building visible parts of the system.

This slice is still planning and gating only.

This slice does not add visible code yet.

The next slice chooses the first `/master` screen target.

## Phase

```text
v012-p2 - First Visible Static /master Build
```

## Safety Level

```text
static/read-only/no-live-data visible code
```

## Build Goal

Make the Master System visibly real with safe local/static screens before runtime, API, live data, automation, or execution exists.

## Candidate First Screens

### Candidate A

```text
Master System Home
Route: /master
```

Reason:

```text
Best first target because it proves the entry point, branding, navigation, and owner-only framing.
```

### Candidate B

```text
Master Console Status
Route: /master/console or existing approved /master subroute
```

Reason:

```text
Best first dashboard target because it can show read-only fixture cards without live data.
```

### Candidate C

```text
Dev Console Progress
Route: /master/dev or existing approved /master/dev subroute
```

Reason:

```text
Best first dev target because it ties visible UI to the roadmap/slice workflow.
```

## Planned Slice Chain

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

## Allowed Work In This Phase

```text
static /master page polish
static navigation cleanup
static screen scaffold
read-only fixture cards
empty state
error/offline copy
disabled controls
visual inspection checklist
smoke checks
rollback notes
```

## Blocked Work In This Phase

```text
runtime server
API listener
API route implementation
live data connection
database reads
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

## Owner Gate Rule

Every slice remains owner-gated.

Choosing the first screen target does not implement it.

Adding a static screen scaffold does not create runtime behavior.

Adding disabled controls does not enable live actions.

Adding fixture data does not connect live data.

Passing checks does not approve the next slice.

## Manifest Folder Rule

Manifest JSON files are kept under:

```text
Manifest json
```

This slice does not add a new root-level manifest JSON file.

## Not Built In This Slice

No visible code is added in this slice.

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
v012-p2-s2 - Choose first /master screen target
```
