# PR37-155 local scheduler cadence integrity repair

**Existing partial transaction only.** PR37-155 scheduler registry, with its
already implemented cadence/revision logic. Forward sequence remains paused at
184. No new worker, dispatch adapter, schedule authority, production action,
database rewrite, hosted CI or transaction status change.

## Reproduced defects

A valid existing server-configured schedule row could be resealed with an
earlier due time and accepted for nomination after only one second despite a
60-second interval. A later invented due time could delay legitimate work,
and a changed interval could be bypassed by shortening the stored due. The
same native row accepted altered change timestamps and an arbitrarily delayed
next due after nomination. An equivalent instant expressed with a noncanonical
timezone offset also passed the direct row check, despite its different
lexicographic indexed value.

## Repair

- Reconstruct the bounded native scheduler configuration history and require the
  registry row's exact latest config revision and digest, immutable definition,
  and canonical timestamp format. Support the old pre-156 configuration receipt
  without an impact-preview pin; it extended unchanged due time on reconcile,
  unlike later receipts which preserve unchanged jobs.
- Stream retained nominations through a separate cadence timeline. Recreate the
  first due from configuration, advance precisely on changes/tombstones,
  require each retained nomination's due/time/revision consistency, and derive
  the next due from its nominated time and original interval. Existing archived
  nomination and previous-receipt checks are retained.
- For legacy stores that retained only the last nomination, enforce the
  independent minimum possible due and the known last nomination's exact future
  cadence. Do not invent unavailable earlier history; future retained receipts
  must be exact. Equal timestamps in independent tables do not establish global
  ordering; a strictly earlier subsequent config cannot authenticate an older
  nomination.
- Reject noncanonical UTC timestamps rather than compare only instants, since
  due inventory uses an SQLite text index. Bound text before decoding native
  schedule/config/history rows; reject missing/oversized last receipt separately
  from an absent one. Current registry and retained config field shapes remain
  exact without rejecting the known pre-preview compatibility form.

The indexed due-inventory selection algorithm is unchanged. The bounded direct
registry read, nomination, reconcile, and explicit preview/settlement validation
reject corrupt retained cadence. A row hidden by a corrupt index until a
registry validation remains a limitation of the separate inventory contract;
no full store scan per tick was added. Local unsigned receipt chains are not
proof against rewriting every independent native source simultaneously.

## Validation and rollback

Focused synthetic tests cover all reproduced timestamp/cadence corruption,
resealed historical nomination and config pins, current-revision replay,
oversized last receipt, same-clock config transitions, unchanged other jobs,
legacy configuration/cadence and truncated-history compatibility. Existing
scheduler, revision, missed-run, windows, cadence and due inventory tests run
alongside the new regressions.

Actual historical source compatibility: create a disposable SQLite fixture
using original commit `700a80deb13593a78e7a6f89dff8521f8c00526f` (PR37-155).
Two config revisions, two schedules, two nominations retained only the last.
Open using the candidate's existing additive DDL, validate both schedules and
original nomination, reconcile a 120-second policy, archive the original receipt,
nominate on the next exact due, verify both receipts and SQLite quick_check.
Successful, including a second read under the final timestamp checks.

```sh
python -m unittest tests.test_pr37_autonomy_scheduler_integrity \
  tests.test_pr37_autonomy_scheduler tests.test_pr37_autonomy_schedule_revision \
  tests.test_pr37_autonomy_missed_runs tests.test_pr37_autonomy_maintenance_windows \
  tests.test_pr37_autonomy_cadence tests.test_pr37_autonomy_due_inventory -v
```

No schema or receipt version change. Source-only revert is the rollback; no
persisted data transformation is performed. Actual execution, load at scale,
deployment and owner acceptance remain unverified. The transaction stays
`PARTIAL_VALIDATION_PENDING`.

Exact local results, Python 3.12 and disposable synthetic data:
- 136/136 focused scheduler/cadence/revision/window/inventory tests passed.
- Original PR37 `8dc94e116096b873c9cc4514ce8186fc7ea91d8f` plus this repair:
  1,833/1,835 passed. The two unchanged pre-existing planning-profile
  failures are separately addressed by draft PR45.
- Draft PR45 + draft PR46 + this isolated repair source: 1,862/1,862 passed.
- Original pre-156 source compatibility fixture and SQLite quick_check passed.
