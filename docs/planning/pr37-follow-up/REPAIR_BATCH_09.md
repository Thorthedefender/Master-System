# PR51 repair batch 09 — scoped event metric presentation

Reviewed base `bf4f7d11ddcb618318831cc25c9f1ba78ea691c6`. Bounded read-only presentation correction, not server, performance, operational or numbered acceptance.

The existing technical event metric screen displayed invalid numeric values and could display percentile values alongside a warning that they had been withheld. It rendered values without checking the reported sample count, consistency, UTC window, or read-only snapshot schema. The corrected presentation recognizes the exact existing metric response contract: honest nonnegative integer counts, unavailable malformed values, consistent duplicate-ratio numerator and denominator, validated UTC window, explicit sample coverage, percentiles withheld for empty, contradictory or capped samples, and an explicit external-effects-not-measured label. Genuine zero values remain visible. No endpoint, request credential handling, scope rules, journal calculations, alert behavior, polling, execution or business-data changes.

Source evidence: original UI blob `776dc74d08283cc84e130163fa5549226aa4f1e5`. Existing source-only `services/fabric/msc_technical_event_journal.py` blob `1d0d07a9523f55ef9317605e10eb9f6048b8366c` defines the exact UTC timestamp, read-only flag, numeric counts, 10,000 sample cap, null truncated percentiles and external-effects flag. It was read only, never imported or executed.

- `node --test tests/test_pr51_technical_event_metric_display.js`: original 4/13 passed, nine reproduced failures; corrected 13/13. Stubbed GET results and synthetic credentials only; no actual HTTP, live account, journal, events or external effects.
- `node --check apps/master-system/web/assets/technical-events.js`: pass.
- Existing late-response/clear fencing and completed read states remain verified only in the local fixture. Actual browser/host, measured performance and full integration remain pending. No original numbered status promotion, production, CI or deployment.
