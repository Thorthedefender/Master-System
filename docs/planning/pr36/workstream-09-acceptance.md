# PR36 workstream 09 — Fabric efficiency acceptance report

Status: transactions 401–450 implementation submissions, including partial integrations. No executable or production acceptance.

The historical 134668 events are not a verified current baseline. The opt-in technical journal separates logical events from physical occurrence receipts, preserves exact operation replay, and limits unchanged transitions, retry telemetry, and health telemetry to receipts without new logical work. Existing native fabric producers and consumers have **not** migrated to the journal. No native event reduction is claimed.

| Metric | Fresh baseline | Fresh after |
|---|---|---|
| Native physical / logical events | Not measured | Not measured |
| Useful state transitions | Not measured | Not measured |
| Duplicate ratio and per-origin fan-out | Not measured | Not measured |
| Held loops, consumer backlog and lag | Not measured | Not measured |
| Dead letters and recovery receipts | Not measured | Not measured |
| Synthetic throughput, peak memory and census latency | Not measured | Not measured |

Policy defaults: 16 logical events per stream/correlation epoch; explicit correction receipt and new operation required after hold. Pending logical publication cap 1000 per stream, measured against the minimum persisted subscriber checkpoint (or zero if no registered subscriber). Three reported transient failures open the consumer-stream circuit; poison reports hold immediately. Operator release retries the immutable event after an attested adapter correction; it never skips a predecessor or verifies a real correction independently. No automatic timer-based reset, lease worker or delivery adapter. Explicit leased derivative publishing requires a consumed useful parent; unmarked direct producers are not automatically treated as leased workers. Round-robin consumption is bounded per request, with one transaction per event, not a global fair scheduler. Subscriber retirement and backfill policy remain pending.

Occurrence archive requires a cutoff at least 30 days old, explicit preview, bounded row count and full-row digest verification in the same transaction. Logical events, outbox, consumer checkpoints, operation receipts and archived occurrence replay remain preserved. This is logical separation, not physical compaction or guaranteed space savings. No purge of required evidence. Native legacy event rows remain untouched and unverified for logical identity.

UTC calendar-day duplicate alert uses duplicate occurrences / logical events with a provisional 0.5 threshold. Duplicate-only windows are reported separately. Loop alerts deduplicate by stream, correlation epoch and UTC window. Metrics are aggregate and fixed-cardinality; lag is sampled per authorized consumer-stream pair, with exact percentiles withheld beyond 10000 samples. Oldest age remains calculated across the full set. The combined audit comprises two read snapshots, not an atomic combined snapshot.

Verification commands (not executed):
- `python -m unittest discover -s tests -p 'test_pr36_technical_event_journal.py'`
- `python -m scripts.bench_pr36_technical_event_efficiency --size 100`
- `python -m scripts.bench_pr36_technical_event_efficiency --size 134668`
- `python -m ops.maintenance.msc_pr36_legacy_efficiency_audit fabric /path/to/authorized/fabric-copy.sqlite3`

Benchmark baseline is a deliberately naive synthetic append-only table, not existing native fabric performance. The same deterministic workload presents one change, duplicate, no-op, retry and health occurrence per operation. Compare logical scheduling and measured throughput, not physical storage savings. The high-volume workload is a soak harness, not a completed overnight test. Execute full suite, migration and fault/race tests against isolated authorized copies; validate real native producer/consumer integration, retention requirements, browser and host metrics before acceptance. GitHub DNS resolution blocked local checkout. No live conversion, external dispatch, manual Actions, merge or deployment.
