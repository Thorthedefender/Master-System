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

## v011-p1-s2 Architecture Update

Local model integration remains planned architecture only.

No local model is called.

No local model is updated.

No local model training is built.

No embeddings are built.

No vector store is built.

No model memory writes are built.

Future local model work requires later Thor-approved slices.

## v011-p1-s3 AI Documentation Update

Local model integration remains planned architecture only.

Local models must not be silently changed.

Local models must not receive updates without Thor approval.

Local model memory must not be written in this slice.

No local model is called in this slice.

No local model is updated in this slice.

No local model training is built in this slice.

No embeddings are built in this slice.

No vector store is built in this slice.
