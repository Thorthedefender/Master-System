# v013-p0-s3 Not-Allowed Work Boundary

Status: ready for Thor review

Classification: MY EYES ONLY

Audience: Thor owner/developer only

## Slice

```text
v013-p0-s3 - Define not-allowed work
```

## Purpose

This slice explicitly defines the work that is not allowed while v013 remains in the planning and scope phase.

v013-p0-s2 defined the safety boundary.

v013-p0-s3 defines the hard no-build list before affected files, routes, and docs are mapped in the next slice.

## Not-Allowed Work

The following work must stay locked:

```text
Dev Dashboard runtime
runtime dashboard behavior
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

## Allowed Work

The following work remains allowed in this slice:

```text
static wording
static HTML copy
planning documentation
review documentation
progress evidence
acceptance checklist text
roadmap metadata
manifest metadata
smoke-check text anchors
checker wrappers
```

## Hard Rules

Passing checks alone does not approve work.

The next slice does not begin automatically.

Thor approval is required before advancing.

AI must not approve its own work.

Checker scripts must not approve a gate.

No Dev Dashboard runtime is built in this slice.

No localhost route is built in this slice.

No runtime server is built in this slice.

No API listener is built in this slice.

No API route is added in this slice.

No JavaScript behavior is added in this slice.

No enabled control is added in this slice.

No command runner is built in this slice.

No live data is connected in this slice.

No automation is enabled in this slice.

No release, deployment, push, or tag is performed in this slice.

## Current Checker

```cmd
.\scripts\master_system_v013_p0_s3_check.cmd
```

Expected:

```text
RESULT: PASS
```

## Next Step

```text
v013-p0-s4 - Map affected files/routes/docs
```
