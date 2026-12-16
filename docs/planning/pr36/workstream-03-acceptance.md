# Workstream 03 — Stopped handoff recovery

Implementation checkpoint for 101–150. Formal acceptance not established.

| Metric | Fresh before | Fresh after |
|---|---|---|
| Stopped adapter operations by destination and state | Not measured | Not measured |
| Master projection stopped jobs | Not measured | Not measured |
| Verified receipt matches | Not measured | Not measured |
| Legacy and unresolved policy holds | Not measured | Not measured |
| Handoff transaction p50/p95 and queue lag | Not measured | Not measured |

Do not combine adapter operation counts and Master projection counts. No decrease, production throughput, or exactly-once claim is made. Only the sandbox implements the upgraded receiving contract; native destinations require compatible authenticated capability and receipt contracts, and configured credentials. Internal HTTP requires signed receipts. Master projection receipt reconciliation remains separate.

## Acceptance gates

- Two startup cycles on an isolated copy of the historical database; no changes to legacy pending/terminal state, no automatic replay, integrity and foreign-key checks.
- Full synthetic receipt, lease, cancellation, credential rotation, crash/restart, scope and UI regression tests.
- Fault injection before/after send and before receipt commit; remote receipt lookup must resolve unknown outcomes without another side effect.
- Execute the synthetic load harness and compare measured latency/queue lag using a documented workload.
- Verify each native destination contract and explicit owner permissions, collect fresh comparable before/after snapshots and owner sign-off.

## Reproducible commands

`python -m unittest discover -s tests/ingest -p 'test_pr36*.py'`

`python ops/maintenance/msc_ingest_handoff_load.py --rows 10000`

`python ops/maintenance/msc_ingest_handoff_audit.py /path/to/authorized/ingest.sqlite3`

All are unexecuted at this checkpoint. No deployment or production mutation authorized.

Focused evidence fixture: `tests/ingest/test_pr36_handoff_evidence.py` includes clock jumps, acknowledgement rollback, cancellation, synthetic credential rotation/signature validation, two startup cycles and 20 interrupted operations across reopened SQLite connections. Added, not executed. These fixtures do not establish the remote host contract or exactly-once behavior. Latency harness is synthetic SQLite transaction/fixture lag only, not end-to-end transport.
