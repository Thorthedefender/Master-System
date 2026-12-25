# PR37 transaction ledger report

The status report is a read-only documentation utility. Use it from the checkout to generate a fresh transaction/commit report without copying old counts from the pull request description.

```sh
python3 scripts/pr37_ledger_report.py
python3 scripts/pr37_ledger_report.py --format json
python3 scripts/pr37_ledger_report.py --baseline-plans-dir /path/to/older/plans
python3 -B tests/test_pr37_ledger_report.py
```

The optional `--plans-dir` parameter selects a separate copy of the planning documents. The default is `docs/planning/pr37`.

The report checks that the canonical [master ledger](README.md) contains exactly 500 distinct sequential IDs and that all ten detailed workstream tables contain the corresponding 50 rows with identical titles and statuses. It rejects missing, duplicate, malformed or inconsistent rows and unknown statuses. Text output summarizes the counts and first open transaction; JSON output includes counts by workstream and partial-pending transaction IDs. A clean report proves documentation consistency, not runtime behavior, test acceptance, execution authority, or deployment readiness. The utility does not modify the ledger or any runtime data.

## Local evidence

At the documentation baseline `bf0779aebebfe5272f1bd86dd043c43dd2b6bf25`, all eleven source Markdown blobs were matched against their Git object IDs. The utility confirmed 500 rows and ten workstreams, with 120 implemented pending validation, 64 partial pending validation, 316 open, no verified entries, and first open transaction 185. Fourteen isolated unit tests passed, including read-only checking and malformed/inconsistent document cases. This does not extend the earlier runtime regression evidence or promote any transaction status.


## Snapshot comparison

Supply an older independently selected complete planning snapshot with
`--baseline-plans-dir`; both snapshots are validated before comparison.
The report identifies exact transaction numbers whose titles or statuses
changed and provides positive and negative status count deltas. A title-only
change is kept separate from
a status change. This comparison does not detect unrelated edits to
acceptance criteria or historical prose, infer the source commit, or
establish functional acceptance. A caller should record the separately
verified Git commit for each snapshot.

Five added isolated tests cover unchanged snapshots, status deltas,
title-only changes, rejection of inconsistent older snapshots, and JSON
comparison output. The full reporting utility suite passed 19/19.
