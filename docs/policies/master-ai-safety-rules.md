# Master AI Safety Rules

Status: v010-p4-s4 baseline

Classification: MY EYES ONLY

Audience: Thor owner/developer only

Public-facing: false

## Purpose

This document defines the private owner-gated Master AI safety rules for the Market Manager Platform.

This is documentation and contract structure only.

No AI execution is built in this slice.

## Locked AI Flow

```text
Local -> Master -> Lab -> Thor Approve -> Master -> Local Model
```

This flow is not executable in this slice.

## Core Rules

### mai-safety-001 — Owner approval required

Master AI must remain Thor-approved and owner-gated.

### mai-safety-002 — No self-approval

Master AI must not approve itself.

### mai-safety-003 — No silent code changes

Master AI must not silently change code.

### mai-safety-004 — No model calls

No model calls are built in this slice.

### mai-safety-005 — No prompt execution

No prompt execution is built in this slice.

### mai-safety-006 — No memory writes

No memory writes are built in this slice.

### mai-safety-007 — No learning

No learning is built in this slice.

### mai-safety-008 — No code generation

No code generation is built in this slice.

### mai-safety-009 — No tool calls

No tool calls are built in this slice.

### mai-safety-010 — Locked flow

AI flow remains locked as Local -> Master -> Lab -> Thor Approve -> Master -> Local Model.

## Private Boundary

```text
MY EYES ONLY
Thor owner/developer only
not public-facing
Thor-approved and owner-gated
```

## Must Not Happen In This Slice

- AI execution
- model calls
- prompt execution
- learning
- memory reads
- memory writes
- vector storage
- embeddings
- model training
- data ingestion
- proposal generation
- proposal execution
- automatic approvals
- self-approval
- silent code changes
- code generation
- tool calls
- local model updates
- Lab AI handoff execution
- runtime server behavior
- API routes
- database changes
- monitoring runtime
- push notification runtime
- dangerous automation

## Contract

```text
apps/master-system/route-contracts/master-ai-safety-rules.json
```

## Next Slice

```text
v010-p4-s5 — Document Lab AI isolation rules
```
