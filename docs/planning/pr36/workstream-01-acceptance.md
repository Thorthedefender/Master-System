# Workstream 01 — ingest review overload: implementation checkpoint

Status: 001–050 implementation submitted; **acceptance not established**. No host deployment or production mutation authorized. Transaction 00 live baseline remains pending.

| Metric | Historical planning reference | Fresh before | Fresh after |
|---|---:|---|---|
| Review required | 1,493 (September 2026, counting definition unverified) | Not measured | Not measured |
| Active staged quarantine | Not comparable to blocked workflow count | Not measured | Not measured |
| Eligible review resolution approval rate | Not available | Not measured | Not measured |
| 100k synthetic review inventory latency and memory | Not available | Not executed | Not executed |

No percentage reduction or live parity claimed. The audit and synthetic load harness record measurements only when executed. The review inventory load harness reports Python allocation peaks, not total RSS/SQLite memory.

## Safety and acceptance gates

- Historical vs active queue, reason/domain/format/confidence, and transition fixtures: regression pending.
- Classification trust, format/archive checks, threshold and route contracts, structured extraction: focused helper evidence where separately recorded; full integration pending.
- Scoped batch and guided review authorization, concurrency, replay, reconsideration, notification and audit fixtures: unexecuted.
- Additive migration and two-startup preservation, interrupted reconciliation replay, dashboard snapshot parity: unexecuted.
- 100k synthetic fixture and clearance metric fixtures: unexecuted.
- Owner scope and host credentials remain disabled by default; no automatic approval or outbound notification added by the batch.
- Confirm host snapshot, migration startup and end-to-end regressions before acceptance or merge.

## Reproducible commands (authorized checkout only)

`python -m unittest discover -s tests/ingest -p 'test_pr36*.py'`

`python ops/maintenance/msc_ingest_review_load.py --rows 100000 --repetitions 5`

`python ops/maintenance/msc_ingest_review_audit.py /path/to/authorized/ingest.sqlite3`

The final command opens the database read-only; the benchmark creates synthetic rows in memory. Store before/after timestamped reports and test receipts with the exact branch revision. Do not interpret absence of errors in implementation as passing validation.

## Isolated validation supplement

Local checkout failed with GitHub DNS resolution error. An isolated reproduction of the count and detail SELECT/CTE with synthetic-only reason matching ran 100,000 rows, three repetitions per scenario. All matched counts and 100-row limits agreed. This was not the exact repository harness.

| Scenario | Matched rows | Median ms | Max ms | Peak Python bytes |
|---|---:|---:|---:|---:|
| Oldest | 100,000 | 52.187 | 52.350 | 104,695 |
| Reason-filtered | 80,000 | 1,607.439 | 1,820.471 | 89,304 |
| Priority | 100,000 | 57.813 | 62.502 | 88,862 |

The reason-filtered path remains a performance concern; no host SLA or load acceptance claimed. Peak Python memory excludes native SQLite allocations. Three isolated mock-DOM renderCounts source-excerpt fixtures passed; checkout-based dashboard test: `node tests/ingest/test_pr36_dashboard_counts.js`. Full API/dashboard integration remains open. Evidence: [isolated load probe](workstream-01-isolated-load-evidence.json).
