# Safety and Approval Boundary

Status: v010-p6-s1 baseline

Classification: MY EYES ONLY

## Purpose

Master System must stay Thor-approved and owner-gated.

AI, Lab AI, local model updates, API routes, control actions, deployments, monitoring, alerts, and live operations must not bypass approval gates.

## Locked AI Flow

```text
Local -> Master -> Lab -> Thor Approve -> Master -> Local Model
```

## Approval Rules

Master AI must not approve itself.

Lab AI must not approve itself.

Local model updates must not happen silently.

Push updates must remain disabled until a later owner-approved slice.

Control actions must remain placeholders until a later owner-approved runtime/control slice.

Monitoring and alert actions must remain placeholders until later owner-approved runtime slices.

## v010-p6-s1 Boundary

This slice adds architecture documentation only.

No approval engine is built in this slice.

No automatic approvals are built in this slice.

No self-approval is built in this slice.

No AI execution is built in this slice.

No Lab AI execution is built in this slice.

No local model update is built in this slice.

No dangerous automation is built in this slice.

## v010-p6-s2 AI Planned Architecture Carry-Forward

Phase 6 Slice 2 adds planned AI architecture documentation only.

New planning docs:

```text
docs/architecture/master-ai-planned-architecture.md
docs/architecture/lab-ai-planned-architecture.md
docs/architecture/local-model-planned-architecture.md
docs/architecture/ai-handoff-planned-architecture.md
docs/architecture/ai-risk-and-rollback-planned-architecture.md
```

The locked AI flow remains:

```text
Local -> Master -> Lab -> Thor Approve -> Master -> Local Model
```

No AI execution, Lab AI execution, model calls, prompt execution, memory writes, local model updates, approval decisions, code generation, tool calls, or dangerous automation is built in this slice.

## v011-p1-s2 Architecture Update

Approval remains manual, owner-only, evidence-based, and explicit from Thor.

Passing checks alone does not approve work.

The next phase does not begin automatically.

Master AI must not approve itself.

Lab AI must not approve itself.

Checker scripts must not approve work by themselves.

A real v0.1.0 tag/release still requires later explicit owner approval.
