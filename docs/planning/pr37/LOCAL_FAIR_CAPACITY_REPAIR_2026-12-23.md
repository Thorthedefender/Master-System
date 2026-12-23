# PR37-159/174 retained capacity evidence repair (with 162 parser fencing)

Existing partial scope only. Forward work remains paused at 184. No new worker,
external action, permission, dispatch, database schema or production change.
Review reservations remain local bookkeeping, not actual execution.

## Reproduced defect

Create and claim a synthetic review task, start a local attempt, record a
review acknowledgment, release the reservation, and cancel the queued task.
With no active reservation, replace the retained acknowledgment receipt with
invalid JSON evidence. The global resource inventory still reported no occupied
slots because an acknowledgment *row* existed, and fair selection on a different
owner/schedule proceeded. The original schedule's stronger per-schedule checks
did not protect cross-owner capacity. Also reject duplicate acknowledgment
authority fields, orphan acknowledgment rows, and future acknowledgment clocks.

## Repair

- A bounded global evidence scan verifies each retained native start/ack pair
  before treating it as settled, including previously released and terminal
  tasks. Require the pending set to be covered by the independently queried
  capacity inventory; fail closed for orphan, invalid or future evidence.
- Preserve per-task and global attempt caps, and distinguish an absent
  acknowledgment from invalid stored text. The existing attempt parser now
  rejects duplicate keys, unknown fields, invalid receipt kinds and oversized
  text before accepting a digest, while preserving the known optional resource
  recheck and retry classification fields. The native SQLite start/ack reads
  bound text before decoding.
- Carry the trusted clock through fair selection, direct reservation capacity
  checks and post-reservation readback. Keep established owner/global limits,
  scheduling, protective cancellation/recovery and no-dispatch boundaries.
- This uses correctness-first bounded ledger verification rather than trusting
  the existence of an acknowledgment or an unsigned mutable cache. Worst-case
  retained history can be expensive; no full-scale latency or physical resource
  utilization guarantee is asserted. A future independently validated compact
  ledger would be needed before increasing the current caps.

## Validation

Focused tests reproduce the two cross-owner failures, malformed and orphan
acknowledgments, and future acknowledgment clocks. A genuine native claim on
another owner after corruption is denied before a task/event/lease mutation.
Valid acknowledgment/release still frees capacity and unresolved work still
consumes it.

```sh
python -m unittest tests.test_pr37_autonomy_fairness_integrity \
  tests.test_pr37_autonomy_task_fairness tests.test_pr37_autonomy_resource_admission \
  tests.test_pr37_autonomy_attempts -v
```

Local synthetic tests only; no actual work was dispatched. No persisted data
rewriting or migration; a source revert is the code rollback. Existing partial
statuses remain unchanged, pending product/hardware/hosted validation.

Local results (Python 3.12, repository-declared dependencies, disposable data):
- 40/40 focused fairness/resource/attempt tests passed.
- Original PR37 `8dc94e116096b873c9cc4514ce8186fc7ea91d8f` plus this
  repair: 1,825/1,827 passed; only the same two planning-profile failures
  addressed separately in draft PR45.
- Draft PR45–48 plus this exact repair source: 1,874/1,874 passed.
- Original PR37-162 commit `3a57596f00180d2dd81b077c7e4093e19977a36e`:
  actual synthetic claim/start/ack/release fixture reopened under the combined
  current additive DDL, original start/ack exactly preserved, zero capacity
  occupied, SQLite quick_check passed.
