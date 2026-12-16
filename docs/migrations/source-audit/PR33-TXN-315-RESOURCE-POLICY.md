# Transaction 315 — scheduled discovery resource policy

Optional deployment environment variable `MSC_MIGRATION_RESOURCE_POLICY` is a JSON object. Example only; adjust caps/reserves for the actual host:

```json
{"timezone":"America/Chicago","start":"22:00","end":"06:00","normal_workers":1,"high_workers":4,"normal_ram_reserve_bytes":1073741824,"high_ram_reserve_bytes":1073741824,"batch_size":16}
```

When unset, the existing `MSC_MIGRATION_DISCOVERY_WORKERS` behavior is unchanged. When set, the policy controls discovery worker caps (takes precedence over the legacy setting). Local-time windows include the start and exclude the end, including overnight windows. Each bounded batch reevaluates time, CPU affinity/cgroup v2 quota and estimated available memory after the configured reserve. Unknown or inadequate RAM blocks the next batch. In-flight reads finish; there is no background job, automatic import, retry, or hard deadline cancellation.

These limits are estimates, not exclusive reservations or hard memory guarantees. Configure actual container CPU/RAM limits externally; cgroup v1 and all nested quota configurations are not fully detected. The discovery response reports batch decisions. This read-only workload has no GPU path; GPU execution remains disabled. Native write concurrency, GPU budget enforcement, cross-service admission and actual Unraid throughput/resource acceptance remain open. Never use this setting as release authorization.

Both root development and Unraid Compose models now pass the two environment settings to Master. The Unraid `.env.example` keeps the scheduled policy blank and discovery serial. Configure the real host-local `.env` only after assessing host headroom; applying the configuration requires a normal Master container recreation. No live deployment change has been performed.
