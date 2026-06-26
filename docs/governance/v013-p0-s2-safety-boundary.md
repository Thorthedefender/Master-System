# v013-p0-s2 Safety Boundary

Status: ready for Thor review

Classification: MY EYES ONLY

Audience: Thor owner/developer only

## Slice

```text
v013-p0-s2 - Define safety boundary
```

## Purpose

This slice defines the safety boundary for v013 before Dev Dashboard roadmap visibility scaffold work proceeds.

v013-p0-s1 confirmed the static foundation, evidence records, smoke checks, rollback notes, and v0.1 lock chain.

v013-p0-s2 defines what the next planning slices may touch and what remains locked until later owner-approved slices.

## Allowed Work Now

The following work is allowed in this slice:

```text
static wording
static HTML section copy
planning documentation
review documentation
progress evidence
acceptance checklist text
roadmap metadata
manifest metadata
smoke-check text anchors
checker wrappers
```

Allowed work must remain review-only and direct-file safe.

Allowed work must not create runtime behavior.

Allowed work must not approve itself.

Allowed work must not unlock the next slice without Thor approval.

## Locked Work

The following work is locked in this slice:

```text
Dev Dashboard runtime
localhost route
runtime router
runtime server
API listener
API route
API write
JavaScript behavior
enabled controls
command runner
live data connection
database write
automation
dangerous automation
release publishing
deployment
GitHub push
Git tag creation
```

## Hard Rules

Passing checks alone does not approve work.

The next slice does not begin automatically.

Thor approval is required before advancing.

AI must not approve its own work.

Checker scripts must not approve a gate.

No runtime server is built in this slice.

No API listener is built in this slice.

No command runner is built in this slice.

No live data is connected in this slice.

No automation is enabled in this slice.

## Current Checker

```cmd
.\scripts\master_system_v013_p0_s2_check.cmd
```

Expected:

```text
RESULT: PASS
```

## Next Step

```text
v013-p0-s3 - Define not-allowed work
```
