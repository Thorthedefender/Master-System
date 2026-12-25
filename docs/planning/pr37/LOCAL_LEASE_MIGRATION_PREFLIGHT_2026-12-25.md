# PR37 review-lease migration reconciliation preflight

The integrated review-lease history repair deliberately denies old leases
without independent retained evidence. A historical mutable lease should
not bootstrap its own authority by being copied into a new history table.
This follow-up provides a **read-only** operator-facing migration diagnostic,
not an automatic reconciler or an acceptance/deployment authorization.

## Use only a separately reviewed offline backup

Use the normal owner-controlled backup process to obtain a standalone,
quiescent SQLite copy, and independently record its SHA-256. No live
MSC database, unreviewed filesystem, or existing active journal is used.
Run the command below from the reviewed source checkout, with the copy and
digest supplied locally by the owner:

```sh
python -m ops.maintenance.msc_pr37_review_lease_migration_preflight \
  --backup /absolute/path/to/offline-copy.db \
  --expected-sha256 <independently-recorded-sha256> \
  --confirm-offline-copy
```

The CLI requires the explicit offline-copy marker. Immutable read-only
SQLite mode, query-only enforcement, no writing of any backup or report
file, absent sidecars, independent digest before/after, bounded file and
receipt sizes and database-query time, SQLite quick/foreign-key checks, and
fixed aggregate reason codes prevent reconstructed data from being
mistaken for current authority. It emits JSON to stdout, with no task
identifiers, lease secrets, raw receipts, or actor details.

- Exit 0: the inspected lease/attempt evidence on this exact copy has no
  detected reconciliation hold. This is **not** a full database,
  runtime, source provenance, or host acceptance certificate.
- Exit 2: a hold was observed, or evidence was unavailable/incomplete.
  Legacy unbound claims, missing historical claim generations or heads,
  unverifiable acknowledged or open attempts, active reservations,
  uncertainty holds, orphaned rows, malformed/oversized receipt and
  unrelated/missing scope are fail-closed. Exit 2 is not permission to
  delete, reset, expire or synthesize evidence.
- A legacy schema lacking the history table can be clear only if it
  has the required review schema and no recorded reservations, lease heads
  or attempts needing independent claim evidence. A database without the
  required review schema reports scope unavailable and cannot establish
  whether this migration is needed; verify the exact owner-approved
  database role and known baseline independently. Never infer it from
  the filename.
- Keep any blocked prior database unchanged; reconcile using an
  independently reviewed evidence-preserving migration/recovery proposal
  on copies and validate rollback before considering the real store.

## Local evidence

Thirteen focused synthetic tests passed in Python 3.12 with the reviewed
integrated PR37 repair source: exact CLI success/hold and confirmation,
offline digest and sidecar guards, valid retained multi-generation
history, legacy missing history with/without claims, reservation without
head, corrupted historical lease after newer claim, pending attempt,
corrupt acknowledged attempt after release, unrelated SQLite scope,
oversized receipt and foreign-key orphan. Tests compare the exact backup
bytes before and after and assert no deployment or repair authority.
State is synthetic and disposable; no live MSC access, no Actions,
no new PR, no production change. The scope checker frontier remains 184;
this does not claim complete PR37-160/162, automatic remediation, or new
native worker execution.

Limits: database bytes capped at 1 GiB, query/verification deadline 30s
(excluding file hashing), task/receipt cardinality capped to existing
review-lane bounds. More extensive or unusual copies receive a hold
rather than truncated success. SQLite immutable mode assumes a genuinely
quiescent, independent backup; pre/post hash detects accidental changes
but is not proof against an adversary with unrestricted filesystem or
database authority.
