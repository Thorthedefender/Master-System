# Workstream 02 — Blocked ingest recovery

Implementation checkpoint for transactions 051–100. **Formal acceptance remains pending.**

| Metric | Historical planning reference | Fresh before | Fresh after |
|---|---:|---|---|
| Blocked ingest | 17 (historical definition not verified) | Not measured | Not measured |
| Blocked/dead-letter workflow rows | Not established | Not measured | Not measured |
| Unknown legacy receipt count | Not established | Not measured | Not measured |
| Retry attempts and outcomes | Not established | Not measured | Not measured |
| Large recovery queue scan | Not established | Not executed | Not executed |

The 17-block reference cannot be subtracted from current quarantine or review totals. No recovery percentage, production SLA, or reduction is claimed. Source-integrity restoration returns to review; unknown downstream outcomes require receipt reconciliation. Scanner and operator action permissions default disabled.

## Gates before acceptance

- Verify two consecutive startups against a copy of the actual legacy database; compare historic failures and integrity checks.
- Run the PR36 blocked, source integrity, upload/staging, projection retry, adapter delivery and recovery control regression suites.
- Run the synthetic large-queue benchmark and confirm cursor progress after restart, at most one candidate per job per page, and no terminal retry.
- Verify production health/receipt endpoint configuration and exact identity; Master projection receipt reconciliation remains pending.
- Capture timestamped read-only baseline and post-upgrade snapshots with matching definitions and exact commit, then obtain owner acceptance.

## Reproducible commands

`python -m unittest discover -s tests/ingest -p 'test_pr36*.py'`

`python ops/maintenance/msc_ingest_recovery_load.py --rows 100000`

`python ops/maintenance/msc_ingest_recovery_audit.py /path/to/authorized/ingest.sqlite3`

Do not deploy or clear quarantine based solely on implementation status.

## Validation status at implementation checkpoint

Regression fixtures: `tests/ingest/test_pr36_recovery_controls.py` (permissions, restart/fairness, legacy history, network/crash/storage). Load harness: `ops/maintenance/msc_ingest_recovery_load.py` (100,000 synthetic operations in 100 jobs, skewed distribution, restart each page). Both are added but unexecuted; do not report benchmark performance until run. Full historical database migration and production reconciliation gates remain open.

## Isolated synthetic selector evidence

Local checkout remains blocked by GitHub DNS resolution. A manually copied selector and minimal supporting definitions ran against a synthetic indexed SQLite database with 100,000 operations, 100 jobs, and 99,901 operations in the largest job. SQLite was reopened for every page. All 100 distinct jobs were reached in five pages of 20, without duplicate job selection within the traversal. No network dispatch occurred.

| Page | Latency (ms) | Selected jobs |
|---:|---:|---:|
| 1 | 222.585 | 20 |
| 2 | 4.186 | 20 |
| 3 | 2.530 | 20 |
| 4 | 2.599 | 20 |
| 5 | 2.929 | 20 |

Median 2.929 ms, max 222.585 ms, peak Python allocation 13,376 bytes (SQLite native memory excluded). The first skewed job page is materially slower. This reproduction does not establish actual service throughput, full benchmark parity, migration safety or production SLA. See [isolated evidence](workstream-02-isolated-load-evidence.json).
