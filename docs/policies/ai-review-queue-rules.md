# AI Review Queue Rules

Status: v010-p4-s9 baseline

Classification: MY EYES ONLY

Audience: Thor owner/developer only

Public-facing: false

## Purpose

This document records the private owner-gated AI review queue rules for the Market Manager Platform.

This is documentation, static data structure, and placeholder route structure only.

No queue processing is built in this slice.

## Locked AI Flow

```text
Local -> Master -> Lab -> Thor Approve -> Master -> Local Model
```

## Rules

AI review queue must remain Thor-approved and owner-gated.

No queue processing is built in this slice.

No live queue ingestion is built in this slice.

No queue item mutation is built in this slice.

No approval decisions are built in this slice.

No automatic approvals are built in this slice.

No self-approval is built in this slice.

No handoff execution is built in this slice.

No AI execution is built in this slice.

No model calls are built in this slice.

No prompt execution is built in this slice.

No code changes are built in this slice.

No code generation is built in this slice.

No local model updates are built in this slice.

No automation is built in this slice.

## Private Boundary

```text
MY EYES ONLY
Thor owner/developer only
not public-facing
Thor-approved and owner-gated
```

## Contract

```text
apps/master-system/route-contracts/ai-review-queue-route.json
```

## Structure

```text
apps/master-system/dev-data/ai-review-queue.json
```

## Route

```text
/master/ai/review-queue
```

## Next Slice

```text
v010-p4-s10 — Add AI evidence bundle placeholder
```
