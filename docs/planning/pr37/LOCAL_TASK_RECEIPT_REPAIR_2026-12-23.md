# PR37-158 local task lifecycle receipt repair

**Existing partial transaction only.** No forward transaction beyond 184, no
new task transition, external execution, worker, grants, production change,
GitHub Actions, schema migration, or product acceptance. The transaction remains
`PARTIAL_VALIDATION_PENDING`.

## Defects reproduced

The native task reader accepted duplicate top-level authority fields in task and
event JSON, because the last duplicate value won the parser. It also accepted
unknown resealed fields claiming a dispatch or verified effect, including a
resealed task that advanced to a real local review reservation while carrying
false extra claims. Oversized receipt strings were parsed without a size bound.
These do not confer external authority, but invalidate the review-only
evidence contract and can poison local bookkeeping.

## Repair

- A separate receipt module defines exact task and event field sets, retaining
  the already supported dependency and preauthorized-recovery pins only where
  they belong. Reject duplicate keys, nonfinite JSON, invalid identifiers and
  hashes, wrong field types, unknown authority/worker/effect fields and excess
  receipt size.
- Bound task/event text in the SQLite core reads before decoding, including
  historical revision reconstruction and new-work event scan. The public
  internal `tasks.verify` helper now uses strict receipt checking for existing
  task/event consumers. No receipt or schema version changes.
- Retained legal lifecycle, scope/config/nomination, deadlines, dependency pins,
  conflict/cancellation and local authority checks are unchanged. Historical
  task state can be reconstructed normally from valid events. This repair does
  not add cross-ledger authority or make unsigned local evidence tamper-proof
  against rewriting all independent sources; external worker and independent
  effect evidence remain unavailable.

## Validation

Synthetic tests cover five actual reproduced failures, malformed nonfinite/BLOB
encoding, historical revision reconstruction, and atomic rejection before
local reservation/event/lock mutation. Existing lifecycle and wider autonomy
suite validation remains local and review-only.

Actual historical source compatibility: create a disposable SQLite store
using original PR37-158 commit `1017c985f265ee9c37248b44ae04c8c5643c2dbe`;
nominate, materialize, and cancel a task. Reopen under the combined local repair
source with the existing current additive DDL, recover the unchanged terminal
receipt and original queued revision, and pass SQLite quick_check. No original
stored receipt is rewritten.

```sh
python -m unittest tests.test_pr37_autonomy_task_integrity \
  tests.test_pr37_autonomy_tasks -v
python -m unittest discover -s tests -p 'test_pr37_autonomy*.py' -v
```

Source-only revert is the rollback; there is no persisted data transformation.
Physical/deployed acceptance and actual execution are not asserted.

Local results (Python 3.12, synthetic data only):
- 22/22 focused task and integrity tests passed; wider autonomy preflight
  with the five reproduced regressions: 578/578.
- Original PR37 head `8dc94e116096b873c9cc4514ce8186fc7ea91d8f` plus this
  repair: 1,827/1,829 passed, only the same two pre-existing planning-profile
  failures addressed separately in draft PR45.
- Draft PR45 + PR46 + PR47 + this repair source: 1,869/1,869 passed.
- Actual original PR37-158 synthetic fixture and SQLite quick_check passed.
