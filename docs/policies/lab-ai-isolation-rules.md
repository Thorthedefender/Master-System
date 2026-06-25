# Lab AI Isolation Rules

Status: v010-p4-s5 baseline

Classification: MY EYES ONLY

Audience: Thor owner/developer only

Public-facing: false

## Purpose

This document defines the private owner-gated Lab AI isolation rules for the Market Manager Platform.

This is documentation and contract structure only.

No Lab AI execution is built in this slice.

## Locked AI Flow

```text
Local -> Master -> Lab -> Thor Approve -> Master -> Local Model
```

This flow is not executable in this slice.

## Core Rules

### lai-isolation-001 — Lab AI is isolated by default

Lab AI must remain isolated until Thor explicitly approves a later execution slice.

### lai-isolation-002 — No sandbox execution

No sandbox execution is built in this slice.

### lai-isolation-003 — No test execution

No test execution is built in this slice.

### lai-isolation-004 — No command execution

No command execution is built in this slice.

### lai-isolation-005 — No code execution

No code execution is built in this slice.

### lai-isolation-006 — No model calls

No model calls are built in this slice.

### lai-isolation-007 — No result ingestion

No result ingestion is built in this slice.

### lai-isolation-008 — No approval decisions

No approval decisions are built in this slice.

### lai-isolation-009 — No AI repair actions

No AI repair actions are built in this slice.

### lai-isolation-010 — Locked flow

AI flow remains locked as Local -> Master -> Lab -> Thor Approve -> Master -> Local Model.

## Private Boundary

```text
MY EYES ONLY
Thor owner/developer only
not public-facing
Thor-approved and owner-gated
```

## Must Not Happen In This Slice

- Lab AI execution
- tests running
- test execution
- command execution
- sandbox execution
- code execution
- model calls
- prompt execution
- automatic test generation
- result ingestion
- log parsing
- artifact syncing
- automatic pass/fail decisions
- approval decisions
- AI repair actions
- code changes
- code generation
- tool calls
- local model updates
- Master AI handoff execution
- runtime server behavior
- API routes
- database changes
- monitoring runtime
- push notification runtime
- dangerous automation

## Contract

```text
apps/master-system/route-contracts/lab-ai-isolation-rules.json
```

## Next Slice

```text
v010-p4-s6 — Add AI handoff boundary structure
```
