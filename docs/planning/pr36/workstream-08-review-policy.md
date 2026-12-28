# PR36 361–390 — Technical learning review policy

The scoped technical extension is separate from native Learning/MSC runtime. Source permissions, evidence receipts, score, impact and proposed configuration value are operator-provisioned attestations, not proof of truth. Existing grants with missing confidence or impact remain held; confidence must be finite and between zero and one. No personal profiling or behavioral prediction is permitted.

- Read-only technical advice and configuration proposals are distinct. Unknown impact, ambiguity, policy holds, unsupported values, conflicting observations or incomplete review scope prevent acceptance.
- The low-risk automation eligibility classification is limited to explicitly allowed read-only technical advice. All decisions still require scoped explicit review. The persisted disable switch defaults off; no automatic worker or native effect is enabled.
- New evidence changes the candidate revision; explicit source supersession preserves the original observation and excludes stale evidence. New evidence holds prior acceptance rather than reapplying it. Declined and retired items do not automatically reopen.
- Individual and bounded batch previews bind current evidence, candidate sequence and configuration version. Decision and configuration history receipts share a SQLite transaction. Replays return the prior receipt; changed operation payloads are rejected. A narrower credential cannot decide a candidate with ungranted current observations.
- Only isolated review settings are writable: review timeout 1–60 (default 10) and batch limit 1–25 (default 5). These values are **not** native runtime settings. Rollback restores the recorded previous value only if the exact approved configuration version remains current and source review permission is still available. Native config apply/rollback and recovery after permission revocation are not implemented.
- Synthetic evaluation compares identical fixed workload fixtures before/after. Calibration bins are based on labeled synthetic scores; no live model drift or correctness claim is made.
- Feedback requires an exact source/evidence grant and an approved config version; idempotent outcome receipts do not create another lesson or apply changes.
- Priority orders active review before terminal records, urgent before routine, then oldest visible observation and stable ID. Priority does not change approval requirements. Cursor stability assumes an unchanged queue.
- One stable notice ID is created for a new logical candidate; notification polling is scoped. No external delivery/acknowledgement worker.
- Explicit retry reserves a durable attempt before submission, up to three total attempts. Busy/locked failures alone qualify for retry; exhausted budget becomes a dead-letter state. An interrupted reservation with an already-committed observation reconciles to completed; otherwise it remains held for operator review, not automatically stolen. No unattended worker.

## Validation gates

Commands (not executed):
- `python -m unittest discover -s tests -p 'test_pr36_technical_learning_review.py'`
- `python -m scripts.bench_pr36_technical_learning_calibration`

Local checkout failed with GitHub DNS resolution error. Synthetic tests, calibration and config comparison, historical database migration, native integration and actual review queue metrics are unverified. The final learning acceptance report is scheduled in transaction 400; this policy is not acceptance evidence. No native effects, live corpus processing, manual Actions, merge or deployment.
