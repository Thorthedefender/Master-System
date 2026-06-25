# Phase Lock Rules

Status: v010-p0-s6 baseline

## Purpose

A phase lock records that Thor has reviewed and accepted the work completed in a phase.

## Phase Lock Requirements

A phase may be locked only when:

1. All required slices in the phase are approved.
2. Evidence exists for each slice.
3. Acceptance tests exist for each slice.
4. Check scripts exist for each slice.
5. Deferred items are documented.
6. No dangerous automation was enabled.
7. Thor approves the phase lock slice.

## What Locking Means

A locked phase may be used as the stable foundation for the next phase.

A locked phase is not frozen forever. Fixes may still be made later through approved fix slices.

## What Locking Does Not Mean

A phase lock does not authorize future runtime features.

A phase lock does not bypass Thor approval.

A phase lock does not allow silent changes.

## Current Lock Candidate

```text
v010-p0-s6 — v0.1 Phase 0 approval lock
```

## Next Linear Target After Lock

```text
v010-p1-s1 — Create /master route shell
```
