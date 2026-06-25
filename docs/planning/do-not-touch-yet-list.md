# Do-Not-Touch-Yet List

Status: v010-p3-s5 baseline

## Purpose

This document records the private owner-gated do-not-touch-yet list structure.

The purpose is to make unsafe, premature, or not-yet-approved work visible without accidentally starting it.

## Data Structure

```text
apps/master-system/dev-data/do-not-touch-yet.json
```

Contract:

```text
apps/master-system/route-contracts/do-not-touch-yet-structure.json
```

## Required Entry Fields

```text
id
title
category
reason
blocked_until
allowed_now
not_allowed_now
revisit_trigger
owner_decision_required
status
```

## Initial Do-Not-Touch-Yet Entries

```text
dnt-001 — Runtime server behavior
dnt-002 — Master AI and Lab AI execution
dnt-003 — Push updates and deployment automation
dnt-004 — Public-facing access and non-owner roles
dnt-005 — Live app registry and child app controls
```

## Locked Rule

Do-not-touch-yet entries must remain locked until Thor explicitly approves a later slice.

## Not Built Yet

This slice does not build:

- live do-not-touch tracker
- automatic backlog changes
- task creation
- priority automation
- roadmap mutation
- issue syncing
- code generation
- AI execution
- runtime server behavior
- dangerous automation

## Next Slice

```text
v010-p3-s6 — v0.1 Phase 3 approval lock
```
