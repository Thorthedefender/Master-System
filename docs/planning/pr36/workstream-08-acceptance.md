# PR36 workstream 08 — Learning review acceptance report

Status: implementation submissions 351–400, including partial integrations. No executable or production acceptance.

The historical 843 review items are not a verified current queue count. The scoped technical review lane uses exact operator-provisioned evidence and independent authorization. Its isolated configuration, rollback and review receipts do not change native Learning settings. Current accepted projection requires matching evidence and configuration history; inconsistent or incomplete evidence is held. Native learning decisions are not rewritten or automatically promoted.

| Metric | Fresh baseline | Fresh after |
|---|---|---|
| Native active review / accepted / retired | Not measured | Not measured |
| Scoped eligible / protected / held | Not measured | Not measured |
| Oldest, median, p95 queue age | Not measured | Not measured |
| Calibration and simulated comparison | Not measured | Not measured |
| Queue latency and peak memory | Not measured | Not measured |
| Retry/dead-letter counts | Not measured | Not measured |

Execute on an authorized isolated checkout (not executed):
- `python -m unittest discover -s tests -p 'test_pr36_technical_learning_review.py'`
- `python -m scripts.bench_pr36_technical_learning_calibration`
- `python -m scripts.bench_pr36_technical_learning_queue --size 1000`
- `python -m ops.maintenance.msc_pr36_legacy_efficiency_audit learning /path/to/authorized/learning-copy.sqlite3`

The legacy audit is aggregate-only and read-only. Every legacy record remains unverified for new technical promotion; no original decision is altered. The new UI distinguishes unauthorized/unavailable data from a valid scoped zero; browser validation remains pending. The routine-pass harness demonstrates bounded explicit staging without approving protected items; it is not an unattended worker or overnight soak. The provisional five-second mean page budget is unmeasured, not a host SLA. Actual native migration, configuration integration, protected review and unattended progression require further work. DNS prevents local checkout; no measured result, live processing, manual Actions, merge or deployment claimed.
