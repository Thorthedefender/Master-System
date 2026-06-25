# Local Model Planned Architecture

Status: v010-p6-s2 baseline

Classification: MY EYES ONLY

Audience: Thor owner/developer only

## Purpose

The local model boundary is planned as a future owner-controlled path for local AI capability.

The local model is not allowed to silently learn, train, update, or write memory.

The local model must remain behind Thor approval gates.

## Planned Future Responsibilities

- receive approved handoff candidates
- assist with local platform knowledge after owner approval
- support private reasoning over approved non-sensitive context
- remain replaceable and rollback-safe
- stay separated from live operations until a later approved runtime slice

## Boundary Rules

Local model updates require Thor approval.

Memory writes require Thor approval.

Training data requires Thor approval.

Embeddings and vector storage require Thor approval.

Local model behavior must be rollback-safe.

No local model path may bypass the locked AI flow.

## Locked AI Flow

```text
Local -> Master -> Lab -> Thor Approve -> Master -> Local Model
```

## Not Built In This Slice

No local model updates are built in this slice.

No model training is built in this slice.

No embeddings are built in this slice.

No vector storage is built in this slice.

No memory reads are built in this slice.

No memory writes are built in this slice.

No data ingestion is built in this slice.

No model calls are built in this slice.

No prompt execution is built in this slice.

No tool calls are built in this slice.

No dangerous automation is built in this slice.
