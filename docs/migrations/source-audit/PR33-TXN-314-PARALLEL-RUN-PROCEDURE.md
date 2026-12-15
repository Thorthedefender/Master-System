# Transaction 314 — owner-controlled behavioral parallel-run review

Use the new offline reviewer after independently capturing authorized source and MSC runs. No source or native engine is invoked by this utility. Do not run potentially state-changing commands merely to collect traces; use approved isolated test contexts.

## Inputs

- Plan JSON: schema `MSC-PR33-PARALLEL-RUN-PLAN-1.0`, project_id `Learning Thor`, source_build_id, destination_build_commit (40 hex), source_lock_sha256 (inventory identity, 64 hex), fixtures. Each fixture has fixture_id (bounded opaque label), fixture_input_sha256, behavior (SHORTHAND, CONTEXT_REUSE or ENGINE_CHAIN), capability_ids (CAP-001 through CAP-483), pat_ids (PAT-001 through PAT-120, may be empty).
- Evidence JSON: schema `MSC-PR33-PARALLEL-RUN-EVIDENCE-1.0`, project_id, source_lock_sha256, pairs (fixture_id, source_trace, destination_trace), command_misses (existing GAP-018 manifest or null). Use GAP-019 trace schema unchanged; capture_ref is a path relative to the owner-controlled local capture root and capture_sha256 is the hash of that file. Build and fixture inputs must match the plan. Captures use a shared, reviewed step mapping, context representation and receipt-contract representation. A source trigger must actually appear in the trace; a USER_EXPLICIT step alone does not prove shorthand recognition.
- Preserve capture files privately, with distinct source and destination file refs, no symlinks; maximum 128 MiB per file. Run against a quiescent directory. Capture byte equality does not authenticate origin or validate the mapping.
- Plan coverage mappings are owner declarations, not coverage verification. Number blocks 001–261, 262–340 and 341–483 are original Audit-1 and newly numbered Sweep-02/Sweep-03 capabilities, not exhaustive sweep rediscovery totals. Missing mappings are reported rather than counted as complete. The plan must be reviewed independently for completeness.

Run from the repository root:

```sh
python -m services.migrations.msc_pr33_parallel_run \
  --plan /private/fixture-plan.json \
  --evidence /private/paired-evidence.json \
  --capture-root /private/captures \
  --build-commit ACTUAL_TESTED_BUILD \
  --source-lock-sha256 ACTUAL_INVENTORY_LOCK_DIGEST
```

The exit code only reports whether planned supplied metadata and capture bytes matched without queued gap candidates. Even zero is not acceptance. Independently review every required fixture, native receipt and source membership, command observations, raw-chat gaps, context/engine chains, and source/native execution. Newly observed differences are next-sweep review candidates, not newly registered aliases or capabilities. Command miss metadata is not byte-verified by this tool. Retain private evidence outside GitHub. TX314 stays open until actual authorized execution and review. No real evidence is included here.
